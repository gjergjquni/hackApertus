"""Reader v2: Apertus reads the OCR text (+ the Swiss QR-bill payload) and returns the extraction.

  python3 scripts/reader.py --ocr out/ocr/ppocrv5.jsonl --split train --ids splits/dev.txt --out out/rd_dev.csv
  python3 scripts/reader.py --ocr out/ocr/ppocrv5.jsonl --split test --out out/rd_test.csv

Input per invoice (built by code, nothing guessed):
  * page text: PDF text layer for born-digital pages, else PP-OCRv5 lines regrouped into rows
    in reading order (top->bottom, left->right);
  * the Swiss QR-bill payload, parsed field by field (ISO 20022 / SIX spec), when a QR code decoded.
Apertus (strict JSON schema) returns the competition fields + VAT rows. Code then verifies:
IBAN mod-97, UID mod-11, QR/RF reference check digits; a value failing its check digits is replaced
only by a candidate that passes them (QR payload first), never repaired digit by digit.
Output CSV: id, extraction, vat_rows, raw, error.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))
os.environ.setdefault("ELSINORE_LLM_CACHE", str(ROOT / "cache/reader"))
from elsinore.gateway import chat, content  # noqa: E402
from invoice.apertus import SYSTEM_PROMPT, normalise, parse_json  # noqa: E402
from invoice.checks import clean_iban, clean_uid, compact, iban_ok, reference_ok, uid_ok  # noqa: E402
from invoice.qrbill import parse as parse_qr  # noqa: E402

MODEL = os.environ.get("READER_MODEL", "apertus-v1-5-70b")
PROMPT_RULES = """
- The text below comes from OCR of scans/photos: characters can be misread (O/0, l/1, S/5, g/9).
  Prefer the value whose check digits or arithmetic are consistent. The QR-bill payload, when given,
  was decoded from the machine-readable code and is exact for IBAN, reference, amount and currency.
- vat_rows: every row of the VAT table as printed: rate in percent (8.1), taxable base, VAT amount.
  Empty list if the invoice prints no VAT table."""

S = {"type": ["string", "null"]}
N = {"type": ["number", "null"]}
SCHEMA = {"name": "invoice", "strict": True, "schema": {
    "type": "object", "additionalProperties": False,
    "required": ["number", "issued_on", "due_on", "currency", "issuer", "subtotal", "total", "payment",
                 "vat_amount", "vat_rate", "vat_rows"],
    "properties": {
        "number": S, "issued_on": S, "due_on": S, "currency": S,
        "issuer": {"type": "object", "additionalProperties": False, "required": ["name", "address", "uid"],
                   "properties": {"name": S, "uid": S, "address": {
                       "type": "object", "additionalProperties": False,
                       "required": ["street", "house_number", "zip", "city", "country"],
                       "properties": {k: S for k in ("street", "house_number", "zip", "city", "country")}}}},
        "subtotal": N, "total": N,
        "payment": {"type": "object", "additionalProperties": False, "required": ["iban", "reference"],
                    "properties": {"iban": S, "reference": S}},
        "vat_amount": N, "vat_rate": N,
        "vat_rows": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                                "required": ["rate_percent", "base", "amount"],
                                                "properties": {"rate_percent": N, "base": N, "amount": N}}},
    }}}


# ------------------------------------------------------------------ perception -> text
def rows_from_lines(lines):
    """OCR boxes -> rows: a box joins a row when its vertical centre lies within the row's band."""
    items = sorted(lines, key=lambda l: ((l[2][1] + l[2][3]) / 2, l[2][0]))
    rows = []
    for t, _s, (x0, y0, x1, y1) in items:
        yc, h = (y0 + y1) / 2, max(1, y1 - y0)
        for r in rows:
            if abs(r["yc"] - yc) <= 0.5 * min(h, r["h"]):
                r["items"].append((x0, t))
                r["yc"] = (r["yc"] * (len(r["items"]) - 1) + yc) / len(r["items"])
                break
        else:
            rows.append({"yc": yc, "h": h, "items": [(x0, t)]})
    rows.sort(key=lambda r: r["yc"])
    return ["   ".join(t for _, t in sorted(r["items"])) for r in rows]


def page_text(p):
    if p["source"] == "text_layer":
        return p["text_layer"].replace("\r", "")
    return "\n".join(rows_from_lines(p["lines"]))


def qr_info(doc):
    for p in doc["pages"]:
        for payload in p.get("qr") or []:
            q = parse_qr(payload)
            if q:
                return q
    return None


def qr_text(q):
    if not q:
        return "(no QR-bill decoded)"
    c = q.get("creditor") or {}
    return "\n".join([
        f"IBAN: {q.get('iban')}",
        f"creditor (payee): {json.dumps(c, ensure_ascii=False)}",
        f"amount: {q.get('amount')}  currency: {q.get('currency')}",
        f"reference type: {q.get('reference_type')}  reference: {q.get('reference')}",
        f"message: {q.get('message')}",
    ])


def messages(doc):
    q = qr_info(doc)
    body = "\n\n".join(f"===== page {p['page']} ({'PDF text' if p['source'] == 'text_layer' else 'OCR'}) =====\n{page_text(p)}"
                       for p in doc["pages"])
    user = f"Swiss QR-bill payload (decoded from the QR code):\n{qr_text(q)}\n\nInvoice text:\n{body[:40000]}"
    return [{"role": "system", "content": SYSTEM_PROMPT + PROMPT_RULES}, {"role": "user", "content": user}], q


# ------------------------------------------------------------------ verification
def verify(ex, q):
    notes = []
    pay = ex["payment"]
    if pay["iban"]:
        fixed, ok = clean_iban(pay["iban"])
        if ok:
            pay["iban"] = fixed
    q_iban = compact(q.get("iban")) if q else None
    if q_iban and iban_ok(q_iban) and not iban_ok(pay["iban"]):
        notes.append(f"iban {pay['iban']} -> QR {q_iban}")
        pay["iban"] = q_iban
    ref = pay["reference"]
    if ref and reference_ok(ref):
        pay["reference"] = compact(ref)
    q_ref = compact(q.get("reference")) if q and q.get("reference") else None
    if q_ref and reference_ok(q_ref) and not (pay["reference"] and reference_ok(pay["reference"])):
        notes.append(f"reference {pay['reference']} -> QR {q_ref}")
        pay["reference"] = q_ref
    uid = ex["issuer"]["uid"]
    if uid:
        fixed, ok = clean_uid(uid)
        if fixed and re.sub(r"\D", "", fixed) == "030006295":  # Elsinore's own number: not the issuer's
            ex["issuer"]["uid"], notes = None, notes + ["uid was Elsinore's own"]
        elif ok:
            ex["issuer"]["uid"] = fixed
    if ex["currency"] is None and q and q.get("currency") in ("CHF", "EUR"):
        ex["currency"] = q["currency"]
        notes.append("currency from QR")
    return ex, notes


def read(doc):
    msgs, q = messages(doc)
    raw = parse_json(content(chat(MODEL, msgs, schema=SCHEMA, max_tokens=1500, timeout=240)))
    if not raw:
        return None, [], raw, ["unparsable"]
    ex, _ = normalise(raw)
    ex, notes = verify(ex, q)
    rows = [r for r in (raw.get("vat_rows") or []) if isinstance(r, dict)]
    return ex, rows, raw, notes


def load_ocr(paths):
    docs = {}
    for p in paths:
        for line in open(p):
            d = json.loads(line)
            docs[d["id"]] = d
    return docs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ocr", nargs="+", required=True)
    ap.add_argument("--split", default="test")
    ap.add_argument("--ids", default=None)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()
    docs = load_ocr(a.ocr)
    if a.ids:
        ids = [l.strip() for l in open(ROOT / a.ids) if l.strip()]
    elif a.split == "test":
        ids = [r["id"] for r in csv.DictReader(open(ROOT / "data/submission.csv"))]
    else:
        ids = sorted(i for i, d in docs.items() if d["split"] == a.split)
    ids = [i for i in ids if i in docs][: a.limit] if a.limit else [i for i in ids if i in docs]

    def job(i):
        try:
            ex, rows, raw, notes = read(docs[i])
            return i, ex, rows, raw, "; ".join(notes)
        except Exception as e:  # noqa: BLE001 - one bad invoice must not stop the run
            return i, None, [], None, f"ERROR {type(e).__name__}: {e}"[:300]

    with ThreadPoolExecutor(a.workers) as pool:
        res = list(pool.map(job, ids))
    with open(ROOT / a.out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "extraction", "vat_rows", "raw", "notes"])
        for i, ex, rows, raw, notes in res:
            w.writerow([i, json.dumps(ex, ensure_ascii=False) if ex else "", json.dumps(rows),
                        json.dumps(raw, ensure_ascii=False) if raw else "", notes])
    print(json.dumps({"n": len(res), "failed": sum(r[1] is None for r in res)}))


if __name__ == "__main__":
    main()
