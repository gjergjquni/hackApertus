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
- vat_rows: ALL rows of the VAT SUMMARY, one per rate, including 0% rows (MWST/TVA/IVA/VAT recap: rate, taxable base, VAT amount), usually
  1 to 3 rows, one per rate: rate in percent (8.1), taxable base, VAT amount as printed. NOT the line
  items. Empty list if no VAT summary is printed.
- vat_amount: the total VAT amount as printed; vat_rate: the main rate in percent.
- subtotal: the amount printed next to the subtotal label (Subtotal / Zwischensumme / Total excl. VAT /
  Sous-total HT / Totale imponibile), even if it does not add up; NOT the base of one VAT rate.
- total: the total to pay as printed in the invoice. Never compute it; null if the invoice prints none.
- currency: from the amounts as printed ("Fr."/"CHF" = CHF, "€"/"EUR" = EUR), not from the vendor's country.
- due_on: these invoices always print a due date (Fällig am / Zahlbar bis / Échéance / Scadenza /
  Due date): return it, even when a payment term ("30 Tage netto") is printed as well."""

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
UID_RE = re.compile(r"CHE[\s\-\.]*(\d{3})[\s\.\-,]*(\d{3})[\s\.\-,]*(\d{3})")
ELSINORE = "030006295"


OCR_DIGIT = str.maketrans({"O": "0", "o": "0", "D": "0", "l": "1", "I": "1", "|": "1", "S": "5", "B": "8", "g": "9"})


def digits_in_text(digits, text):
    """Grounding: the digit sequence occurs in the source (separators and OCR look-alikes ignored)."""
    flat = re.sub(r"\D", "", text.translate(OCR_DIGIT))
    return digits in flat


def swiss_uid(uid, doc_text, notes):
    m = UID_RE.search(uid or "")
    if m and "".join(m.groups()) != ELSINORE:
        if digits_in_text("".join(m.groups()), doc_text):
            return "CHE-{}.{}.{}".format(*m.groups())
        notes.append(f"uid {uid!r} does not occur in the text (not grounded)")
    found = [g for g in (("".join(x.groups()), x) for x in UID_RE.finditer(doc_text)) if g[0] != ELSINORE]
    if found:
        g = found[0][1].groups()
        notes.append(f"uid {uid!r} -> CHE number printed in the text")
        return "CHE-{}.{}.{}".format(*g)
    if uid:
        notes.append(f"uid {uid!r} is not a Swiss UID and none is printed -> null")
    return None


def verify(ex, q, doc_text=""):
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
    # Payment reference = a structured creditor reference (27-digit QR reference or ISO 11649 RF):
    # on all 260 train invoices that print one it passes its check digits; a free-text message,
    # an invoice number or "Fattura ..." is not a reference.
    ref = compact(pay["reference"]) if pay["reference"] else None
    q_ref = compact(q.get("reference")) if q and q.get("reference") else None
    if ref and reference_ok(ref):
        pay["reference"] = ref
    elif q_ref and reference_ok(q_ref):
        notes.append(f"reference {pay['reference']} -> QR {q_ref}")
        pay["reference"] = q_ref
    else:
        if pay["reference"]:
            notes.append(f"reference {pay['reference']!r} is not a structured reference -> null")
        pay["reference"] = None
    # Issuer UID = the Swiss enterprise number CHE-xxx.xxx.xxx (all 371 train UIDs); a foreign VAT
    # number (IE..., ATU...) is not it. Printed check-digit faults are kept as printed (they are
    # what the invoice says, and a reason to refuse it); only the format is normalised.
    ex["issuer"]["uid"] = swiss_uid(ex["issuer"]["uid"], doc_text, notes)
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
    text = "\n".join(page_text(p) for p in doc["pages"])
    ex, notes = verify(ex, q, text)
    rows = vat_rows(raw, ex, notes)
    consistent_subtotal(ex, rows, notes)
    missing_vat_base(ex, raw, rows, text, notes)
    date_order(ex, notes)
    grounded_iban(ex, text, q, notes)
    due_from_term(ex, text, notes)
    house_number(ex, text, notes)
    grounded_amounts(ex, text, q, rows, notes)
    reconcile_vat(ex, text, rows, notes)
    completed_uid(ex, text, notes)
    grounded_reference(ex, text, notes)
    grounded_number(ex, text, notes)
    printed_currency(ex, text, notes)
    city_after_zip(ex, text, notes)
    return ex, rows, raw, notes


def vat_rows(raw, ex, notes):
    """VAT summary rows; a summary's bases add up to the subtotal (else they are line items or misreads)."""
    rows = [r for r in (raw.get("vat_rows") or []) if isinstance(r, dict) and r.get("base") is not None]
    st = ex.get("subtotal")
    tot = ex.get("total")
    if rows and len(rows) <= 4:
        b = sum(r["base"] for r in rows)
        a = sum((r.get("amount") or 0) for r in rows)
        if (st and abs(b - st) <= max(1.0, 0.002 * st)) or (tot and abs(b + a - tot) <= 0.02):
            return rows
    amount, rate = raw.get("vat_amount"), raw.get("vat_rate")
    if rate is not None and rate < 1:
        rate = rate * 100
    if st and amount is not None:
        if rows:
            notes.append(f"{len(rows)} VAT rows do not add up to the subtotal -> one row from the VAT total")
        return [{"rate_percent": rate, "base": st, "amount": amount}]
    return rows if len(rows) <= 4 else []


def consistent_subtotal(ex, rows, notes):
    """Two readings of the net amount compete: keep the one with which subtotal + VAT = total closes.
    If neither closes (an invoice whose arithmetic is wrong), the reading stays as printed."""
    st, tot = ex.get("subtotal"), ex.get("total")
    if not rows or tot is None or any(r.get("amount") is None for r in rows):
        return
    vat, bases = sum(r["amount"] for r in rows), round(sum(r["base"] for r in rows), 2)
    closes = lambda x: x is not None and abs(x + vat - tot) <= 0.02  # noqa: E731
    one_base = st is not None and len(rows) > 1 and any(abs(r["base"] - st) <= 0.005 for r in rows)
    if one_base and not closes(st) and closes(bases):
        notes.append(f"subtotal {st} -> {bases} (sum of VAT bases; subtotal + VAT = total)")
        ex["subtotal"] = bases


def missing_vat_base(ex, raw, rows, text, notes):
    """The net read is one rate's base and a rate row was skipped: total - VAT - net = the skipped base,
    accepted only if that base is printed on the invoice (grounded arithmetic)."""
    st, tot = ex.get("subtotal"), ex.get("total")
    vat = raw.get("vat_amount")
    if vat is None and rows and all(r.get("amount") is not None for r in rows):
        vat = sum(r["amount"] for r in rows)
    if st is None or tot is None or vat is None or not any(abs((r.get("base") or -1) - st) <= 0.005 for r in rows):
        return
    gap = round(tot - vat - st, 2)
    if gap > 0.005 and amount_printed(gap, text):
        ex["subtotal"] = round(st + gap, 2)
        rows.append({"rate_percent": None, "base": gap, "amount": round(vat - sum((r.get("amount") or 0) for r in rows), 2)})
        notes.append(f"subtotal {st} -> {ex['subtotal']} (skipped VAT base {gap} is printed)")


def date_order(ex, notes):
    i, d = ex.get("issued_on"), ex.get("due_on")
    if i and d and d < i:
        ex["issued_on"], ex["due_on"] = d, i
        notes.append("issued_on/due_on swapped (a due date never precedes the issue date)")


IBAN_RE = re.compile(r"\b([A-Z]{2}\s?\d{2}(?:\s?[0-9A-Z]{2,4}){3,8})")
IBAN_LEN = {"CH": 21, "LI": 21, "DE": 22, "AT": 20, "FR": 27, "IT": 27, "SM": 27, "BE": 16, "NL": 18, "LU": 20,
            "IE": 22, "PT": 25, "GR": 27, "ES": 24, "FI": 18, "GB": 22, "MC": 27}


DIGIT_BBAN = {"CH", "LI", "DE", "AT", "BE", "PT", "FI", "ES"}  # BBAN of digits only (as printed on these invoices)


def ocr_iban(c):
    """Undo OCR look-alikes only where the IBAN format requires a digit (check digits; digit-only BBANs;
    Italian/San Marino BBAN after the CIN letter)."""
    head = c[:2] + c[2:4].translate(OCR_DIGIT)
    if c[:2] in DIGIT_BBAN:
        return head + c[4:].translate(OCR_DIGIT)
    if c[:2] in ("IT", "SM"):
        return head + c[4] + c[5:].translate(OCR_DIGIT)
    return head + c[4:]


def grounded_iban(ex, text, q, notes):
    """IBAN as printed: if Apertus' IBAN fails its check digits, take a printed IBAN that passes them and
    differs by OCR look-alikes or extra trailing characters; a printed faulty IBAN stays as printed."""
    iban = ex["payment"]["iban"]
    if not iban or iban_ok(iban):
        return
    cands = []
    for m in IBAN_RE.finditer(text):
        c = compact(m.group(1))
        n = IBAN_LEN.get(c[:2])
        if n and len(c) >= n:
            c = c[:n]
            fixed = ocr_iban(c)
            for x in (c, fixed):
                if iban_ok(x):
                    cands.append(x)
    n = IBAN_LEN.get(iban[:2])
    if n and len(iban) > n and iban_ok(iban[:n]):
        cands.insert(0, iban[:n])
    import difflib
    best = max(cands, key=lambda c: difflib.SequenceMatcher(None, c, iban).ratio(), default=None)
    if best and difflib.SequenceMatcher(None, best, iban).ratio() >= 0.8:
        notes.append(f"iban {iban} -> {best} (printed, check digits valid)")
        ex["payment"]["iban"] = best


TERM_RE = re.compile(r"(\d{1,3})\s*(?:Tage|Tagen|jours|giorni|days)", re.I)


def due_from_term(ex, text, notes):
    if ex.get("due_on") or not ex.get("issued_on"):
        return
    m = TERM_RE.search(text)
    if m:
        import datetime as dt
        d = dt.date.fromisoformat(ex["issued_on"]) + dt.timedelta(days=int(m.group(1)))
        ex["due_on"] = d.isoformat()
        notes.append(f"due_on from term '{m.group(0)}'")


def house_number(ex, text, notes):
    a = ex["issuer"]["address"]
    if a.get("house_number") or not a.get("street"):
        return
    m = re.search(re.escape(a["street"]) + r"\s*,?\s*(\d{1,4}\s?[a-zA-Z]?)\b", text)
    if m:
        a["house_number"] = m.group(1).replace(" ", "")
        notes.append("house_number found after the street in the text")


AMT = r"(\d{1,3}(?:[' ’.,\s]\d{3})*(?:[.,]\d{2}|\.[-–])|\d+(?:[.,]\d{2}|\.[-–]))"  # "12'500.-" = whole francs
SUBTOTAL_LABEL = re.compile(r"(?i)(sub\s?-?total|zwischensumme|nettobetrag|total\s+(?:excl|exkl|hors|net|before|ohne|senza|imponibile|ht)|"
                            r"sous-total|totale\s+imponibile|imponibile\s+totale|netto\s?total|net\s+total|totale?\s+(?:netto|escl)|imponibile)[^\d\n]{0,40}" + AMT)


def amount(s):
    s = re.sub(r"[' ’\s]", "", s)
    s = re.sub(r"\.[-–]$", ".00", s)
    if re.fullmatch(r"\d{1,3}(\.\d{3})+,\d{2}", s) or re.fullmatch(r"\d+,\d{2}", s):
        s = s.replace(".", "").replace(",", ".")
    return float(s.replace(",", ""))


def amount_printed(x, text):
    """Grounding for amounts: x occurs in the text in some thousands/decimal writing."""
    if x is None:
        return False
    for m in re.finditer(AMT, text.translate(OCR_DIGIT)):
        try:
            if abs(amount(m.group(1)) - x) < 0.005:
                return True
        except ValueError:
            pass
    return False


def grounded_amounts(ex, text, q, rows, notes):
    labelled = []
    for m in SUBTOTAL_LABEL.finditer(text):
        try:
            labelled.append(amount(m.group(2)))
        except ValueError:
            pass
    vat_amounts = {round(r["amount"], 2) for r in rows if r.get("amount") is not None}
    labelled = sorted({x for x in labelled if round(x, 2) not in vat_amounts})  # a net amount is never the VAT
    if len(labelled) == 1 and ex.get("subtotal") != labelled[0]:
        notes.append(f"subtotal {ex.get('subtotal')} -> {labelled[0]} (printed next to the subtotal label)")
        ex["subtotal"] = labelled[0]
    base_on(ex, text, rows, notes)
    tot = ex.get("total")
    q_amt = float(q["amount"]) if q and q.get("amount") else None
    if tot is not None and not amount_printed(tot, text) and (q_amt is None or abs(q_amt - tot) > 0.005):
        notes.append(f"total {tot} is printed nowhere (not grounded) -> null")
        ex["total"] = None


VAT_ON = re.compile(r"(?i)\b(?:VAT|MwSt\.?|MWST|TVA|IVA|USt\.?)[^\d\n]{0,12}\d{1,2}(?:[.,]\d{1,2})?\s*%[^\d\n]{0,4}"
                    r"\b(?:on|auf|sur|su|di|von|de)\b\s*(?:CHF|EUR|Fr\.|€)?\s*" + AMT)


def base_on(ex, text, rows, notes):
    """'Subtotal 2'523.77 / VAT 8.1 % on 31'157.63': when the amount read as the subtotal is exactly the VAT on a
    printed base (rate x base), the value column slipped by one row in the layout; the base is the subtotal.
    A subtotal that is merely wrong (printed faults are kept) is never touched."""
    st = ex.get("subtotal")
    if st is None:
        return
    for m in VAT_ON.finditer(text):
        rate = re.search(r"(\d{1,2}(?:[.,]\d{1,2})?)\s*%", m.group(0))
        try:
            r, base = float(rate.group(1).replace(",", ".")), amount(m.group(1))
        except (ValueError, AttributeError):
            continue
        if base != st and abs(round(base * r / 100, 2) - st) <= 0.011:
            notes.append(f"subtotal {st} -> {base} ({st} is the {r}% VAT on the printed base {base})")
            ex["subtotal"] = base
            rows[:] = [{"rate_percent": r, "base": base, "amount": st}]  # the VAT line it proves
            return


NUMBER_LABEL = re.compile(
    r"(?i)(?:Rechnungs?[- ]?(?:Nr|Nummer)\.?|Beleg[- ]?Nr\.?|R[ée]f\.?\s+facture|N[°o]\.?\s+(?:de\s+)?facture|"
    r"Facture\s+(?:N[°o]\.?|Nr\.?)|Fattura\s+(?:N[°o.]?|Nr\.?|numero)|Numero\s+fattura|N\.\s+fattura|"
    r"Invoice\s+(?:No\.?|Number|Nr\.?|#))\s*:?[ \t]+([A-Z]{0,4}[-\s]?\d[\w/\-.]*)")
DATE_LIKE = re.compile(r"\d{1,2}[./]\d{1,2}[./]\d{2,4}$")


def printed_number(text):
    """The value printed right after an invoice-number label, if exactly one distinct value is."""
    vals = {m.group(1).strip(" .") for m in NUMBER_LABEL.finditer(text)}
    vals = {v for v in vals if not DATE_LIKE.match(v)}
    return vals.pop() if len(vals) == 1 else None


def grounded_number(ex, text, notes):
    if ex.get("number") is None:
        v = printed_number(text)
        if v:
            ex["number"] = v
            notes.append(f"number {v!r} printed after an invoice-number label")


RATE_RE = re.compile(r"(?<![\d.,])(\d{1,2}(?:[.,]\d{1,2})?)\s?%")


def reconciles(rows, st, tot):
    if not rows or tot is None:
        return False
    if any(r.get("base") is None or r.get("amount") is None or r.get("rate_percent") is None for r in rows):
        return False
    b, a = sum(r["base"] for r in rows), sum(r["amount"] for r in rows)
    rates_ok = all(abs(round(r["base"] * r["rate_percent"] / 100, 2) - r["amount"]) <= 0.011 for r in rows)
    return rates_ok and abs(b + a - tot) <= 0.02 and (st is None or abs(b - st) <= 0.02)


def reconcile_vat(ex, text, rows, notes):
    """The VAT summary is the set of printed numbers that reconciles: one (base, VAT) pair per printed rate
    with VAT = rate x base, bases + VAT = the printed total. Used only when the rows read do not reconcile,
    and only if exactly one printed set does (a misprinted VAT or total reconciles with nothing: kept)."""
    st, tot = ex.get("subtotal"), ex.get("total")
    if tot is None or reconciles(rows, st, tot):
        return
    import itertools
    nums = set()
    for m in re.finditer(AMT, text.translate(OCR_DIGIT)):
        try:
            nums.add(amount(m.group(1)))
        except ValueError:
            pass
    rates = {float(m.group(1).replace(",", ".")) for m in RATE_RE.finditer(text)}
    rates = sorted(r for r in rates if 0 < r < 30)
    zero = any(float(m.group(1).replace(",", ".")) == 0 for m in RATE_RE.finditer(text))
    pairs = {r: [(b, round(b * r / 100, 2)) for b in nums if b > 0 and round(b * r / 100, 2) in nums] for r in rates}
    sols = set()
    for k in (1, 2, 3):
        for rs in itertools.combinations([r for r in rates if pairs[r]], k):
            for combo in itertools.product(*(pairs[r] for r in rs)):
                rest = round(tot - sum(b + a for b, a in combo), 2)
                if abs(rest) <= 0.02:
                    sols.add(tuple(zip(rs, combo)))
                elif zero and rest > 0 and rest in nums:
                    sols.add(tuple(zip(rs, combo)) + ((0.0, (rest, 0.0)),))
            if len(sols) > 1:
                return
    if len(sols) == 1:
        new = [{"rate_percent": r, "base": b, "amount": a} for r, (b, a) in sols.pop()]
        notes.append(f"VAT rows {[(r.get('rate_percent'), r.get('base'), r.get('amount')) for r in rows]} -> "
                     f"{[(r['rate_percent'], r['base'], r['amount']) for r in new]} (the printed set that reconciles to the total)")
        rows[:] = new


def _subseq(short, long):
    it = iter(long)
    return all(ch in it for ch in short)


def completed_uid(ex, text, notes):
    """A UID printed but cut by OCR ('CHE-89187.193', 8 of 9 digits) is completed from the company records
    only if exactly one registered company has those digits in order AND the issuer's name."""
    if ex["issuer"]["uid"]:
        return
    import difflib
    import sqlite3
    name = (ex["issuer"].get("name") or "").lower()
    toks = {re.sub(r"\D", "", m.group(1)) for m in re.finditer(r"CHE[\s\-.:]*([\d.\s\-]{7,14})", text)}
    toks = {t for t in toks if 7 <= len(t) <= 8}
    if not toks or not name:
        return
    db = sqlite3.connect(ROOT / "data/elsinore.sqlite")
    known = db.execute("select uid, name from vendors union select uid, name from blacklist").fetchall()
    hits = {u for u, n in known for t in toks
            if _subseq(t, re.sub(r"\D", "", u)) and difflib.SequenceMatcher(None, (n or "").lower(), name).ratio() >= 0.85}
    if len(hits) == 1:
        u = hits.pop()
        notes.append(f"uid {u} completed from the company records (printed {sorted(toks)} with digits lost by OCR)")
        ex["issuer"]["uid"] = u


REF_RE = re.compile(r"RF\d{2}(?:\s{0,3}[0-9A-Z]{1,4}){1,7}|\d{2}(?:\s{0,3}\d{5}){5}")


def grounded_reference(ex, text, notes):
    if ex["payment"]["reference"]:
        return
    for m in sorted(REF_RE.finditer(text), key=lambda m: -len(m.group(0))):
        c = compact(m.group(0))
        if reference_ok(c):
            ex["payment"]["reference"] = c
            notes.append(f"reference {c} printed in the text (check digits valid)")
            return


def printed_currency(ex, text, notes):
    chf = len(re.findall(r"\bCHF\b|\bS?Fr\.", text))
    eur = len(re.findall(r"\bEUR\b|€", text))
    want = "CHF" if chf and not eur else "EUR" if eur and not chf else None
    if want and ex.get("currency") != want:
        notes.append(f"currency {ex.get('currency')} -> {want} (amounts printed in {want})")
        ex["currency"] = want


def city_after_zip(ex, text, notes):
    """The city is kept as printed after the postcode, typos included (the labels do). A printed typo repeats
    the same way on every address block; an OCR misread does not. So the spellings after the postcode vote,
    and the model's reading wins ties."""
    a = ex["issuer"]["address"]
    z, city = a.get("zip"), a.get("city")
    if not z or not city:
        return
    import difflib
    from collections import Counter
    votes = Counter()
    for m in re.finditer(r"(?<!\d)" + re.escape(z) + r"\s+([A-Za-zÀ-ÿ'’.\- ]+?)(?:\s{2,}|\s*[·|,•]|$)", text, re.M):
        cand = m.group(1).strip()
        if cand and difflib.SequenceMatcher(None, cand.lower(), city.lower()).ratio() >= 0.75:
            votes[cand] += 1
    if not votes:
        return
    best, n = votes.most_common(1)[0]
    if best != city and n > votes.get(city, 0):
        notes.append(f"city {city!r} -> {best!r} (as printed after the postcode, {n}x)")
        a["city"] = best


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
