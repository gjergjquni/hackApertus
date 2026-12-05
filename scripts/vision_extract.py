"""Reader v2: Apertus 70B (vision) reads every invoice from its page images (+ PDF text layer).

  LLM_BASE_URL=https://gateway.keera.ch/api/v1 LLM_API_KEY=... \
  python3 scripts/vision_extract.py --split train --ids splits/dev.txt --limit 40 --out out/vx_train.csv
  python3 scripts/vision_extract.py --split test --out out/vx_test.csv

Output CSV: id, extraction (competition fields), vat_rows (JSON list), raw (model JSON).
One cached call per invoice (src/elsinore/gateway.py cache), so a re-run replays identical answers.
Prompt: invoice.apertus.SYSTEM_PROMPT (teammates') + VAT table rows; normaliser: invoice.apertus.normalise.
"""

from __future__ import annotations

import argparse
import base64
import csv
import io
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))
os.environ.setdefault("ELSINORE_LLM_CACHE", str(ROOT / "cache/vision"))
from elsinore.gateway import GatewayError, chat, content  # noqa: E402
from invoice.apertus import SYSTEM_PROMPT, normalise, parse_json  # noqa: E402
from invoice.checks import clean_iban, clean_uid, compact, reference_ok  # noqa: E402

MODEL = os.environ.get("VX_MODEL", "apertus-v1-5-70b")
EXTRA_RULES = """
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


def pages(pdf: Path, dpi: int, max_pages: int):
    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument(pdf)
    imgs, text = [], []
    n = len(doc)
    keep = list(range(n)) if n <= max_pages else list(range(max_pages - 1)) + [n - 1]  # last page holds the slip
    for i in keep:
        page = doc[i]
        text.append(page.get_textpage().get_text_range())
        img = page.render(scale=dpi / 72).to_pil().convert("RGB")
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=85)
        imgs.append(base64.b64encode(buf.getvalue()).decode())
    t = "\n\n".join(f"--- page {k + 1} ---\n{x}" for k, x in zip(keep, text))
    return imgs, (t if len(t.strip()) > 200 else "")


def read_one(pdf: Path, dpi: int, max_pages: int):
    imgs, text = pages(pdf, dpi, max_pages)
    user = [{"type": "text", "text": "Extract the invoice. " + (
        "The PDF's own text layer (exact characters) follows the images.\n" if text else "The pages are scans or photos.")}]
    user += [{"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b}"}} for b in imgs]
    if text:
        user.append({"type": "text", "text": text[:30000]})
    msgs = [{"role": "system", "content": SYSTEM_PROMPT + EXTRA_RULES}, {"role": "user", "content": user}]
    raw = content(chat(MODEL, msgs, schema=SCHEMA, max_tokens=1500, timeout=240))
    return parse_json(raw)


def clean(raw: dict | None):
    if not raw:
        return None, []
    ex, _ = normalise(raw)
    iban = ex["payment"]["iban"]
    if iban:
        fixed, ok = clean_iban(iban)
        ex["payment"]["iban"] = fixed if ok else iban
    ref = ex["payment"]["reference"]
    if ref and reference_ok(ref):
        ex["payment"]["reference"] = compact(ref)
    uid = ex["issuer"]["uid"]
    if uid:
        fixed, ok = clean_uid(uid)
        ex["issuer"]["uid"] = fixed if ok and fixed else uid
    rows = [r for r in (raw.get("vat_rows") or []) if isinstance(r, dict)]
    return ex, rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="test")
    ap.add_argument("--ids", default=None)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--out", required=True)
    ap.add_argument("--dpi", type=int, default=150)
    ap.add_argument("--max-pages", type=int, default=4)
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()
    if a.ids:
        ids = [l.strip() for l in open(ROOT / a.ids, encoding="utf-8") if l.strip()]
    elif a.split == "test":
        ids = [r["id"] for r in csv.DictReader(open(ROOT / "data/submission.csv", encoding="utf-8"))]
    else:
        ids = sorted(p.stem for p in (ROOT / "data" / a.split).glob("*.pdf"))
    ids = ids[: a.limit] if a.limit else ids

    def job(i):
        try:
            raw = read_one(ROOT / "data" / a.split / f"{i}.pdf", a.dpi, a.max_pages)
            err = ""
        except (GatewayError, Exception) as e:  # noqa: BLE001 - one bad invoice must not stop the run
            raw, err = None, f"{type(e).__name__}: {e}"[:300]
        ex, rows = clean(raw)
        return i, ex, rows, raw, err

    with ThreadPoolExecutor(a.workers) as pool:
        results = list(pool.map(job, ids))
    with open(ROOT / a.out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "extraction", "vat_rows", "raw", "error"])
        for i, ex, rows, raw, err in results:
            w.writerow([i, json.dumps(ex, ensure_ascii=False) if ex else "", json.dumps(rows),
                        json.dumps(raw, ensure_ascii=False) if raw else "", err])
    bad = [r[0] for r in results if r[1] is None]
    print(json.dumps({"n": len(results), "failed": len(bad), "failed_ids": bad[:10]}))


if __name__ == "__main__":
    main()
