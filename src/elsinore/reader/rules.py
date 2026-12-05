"""Grounding rules: code checks what Apertus read against what is printed.

Principles (each rule below is one of them applied to one field):
  1. Grounded: a value must occur in the printed text or in the QR-bill payload. A value printed
     nowhere is replaced by a printed candidate or dropped (null); it is never invented.
  2. Standards first: identifiers must pass their check digits (IBAN mod-97, UID mod-11, QR/RF
     references); OCR look-alikes are undone only where the standard requires a digit.
  3. As printed, faults included: the labels keep printed typos and printed wrong amounts (they are
     reasons to refuse payment). Arithmetic is used only to choose between printed readings, never
     to compute a value that is not printed.

Every rule is `rule(d: Draft) -> None`, edits the draft in place and writes a note for each change,
so every extraction carries its own audit trail. RULES fixes the order.
"""

from __future__ import annotations

import datetime as dt
import difflib
import itertools
import re
from collections import Counter
from dataclasses import dataclass, field

from invoice.checks import clean_iban, compact, iban_ok, reference_ok

from ..settings import Buyer
from ..tools import uid_valid
from .amounts import AMOUNT, ROUNDED_VAT, SAME_AMOUNT, SUMS_CLOSE, digits_view, is_printed, parse_amount, printed_amounts, vat_of
from .identifiers import (IBAN_LENGTH, UID_FRAGMENT_RE, UID_RE, digits_in_text, format_uid, is_subsequence,
                          iban_printed, printed_ibans, printed_reference, printed_uids)
from .geometry import dates_in
from .text import ROW_GAP
from .lexicon import SUBTOTAL_LABEL_RE, CURRENCY_MARKS, LEGAL_FORM_MISREADS, LEGAL_FORM_RE, NUMBER_RE, OTHER_NUMBER_RE, RATE_RE, SUBTOTAL_RE, TERM_RE, TOTAL_LINE_RE, VAT_ON_BASE_RE

# Similarity thresholds (difflib ratio) for "the same word, read differently".
IBAN_SIMILAR = 0.80          # a printed IBAN replaces the read one only if it is this close
CITY_SIMILAR = 0.75          # a spelling after the postcode counts as the same city
NAME_SIMILAR = 0.85          # issuer name vs the company records, to complete an OCR-cut UID

MAX_VAT_ROWS = 4             # a VAT summary has one row per rate; more rows are line items
MAX_RATE_PERCENT = 30


@dataclass
class Draft:
    """One invoice being read: the model's answer, the evidence, and the trail of changes."""

    ex: dict                       # extraction in the competition schema
    raw: dict                      # the model's raw JSON (VAT fields included)
    text: str                      # all page texts
    qr: dict | None                # parsed QR-bill payload
    buyer: Buyer
    registered: list = field(default_factory=list)   # (uid, name) of known companies (vendors, blacklist)
    rows: list = field(default_factory=list)         # VAT summary rows {rate_percent, base, amount}
    dates_by_position: dict = field(default_factory=dict)   # geometry.dates_under_labels of the document
    scanned: bool = False                                    # some page was read by OCR (not a text layer)
    notes: list = field(default_factory=list)

    def note(self, msg: str) -> None:
        self.notes.append(msg)

    @property
    def vat_total(self) -> float | None:
        if self.rows and all(r.get("amount") is not None for r in self.rows):
            return sum(r["amount"] for r in self.rows)
        return None


# ------------------------------------------------------------------ identifiers
def iban_from_qr(d: Draft) -> None:
    """IBAN: normalised when valid; the QR-bill IBAN wins over a read one that fails mod-97."""
    pay = d.ex["payment"]
    if pay["iban"]:
        fixed, ok = clean_iban(pay["iban"])
        if ok:
            pay["iban"] = fixed
    q_iban = compact(d.qr.get("iban")) if d.qr else None
    if q_iban and iban_ok(q_iban) and not iban_ok(pay["iban"]):
        d.note(f"iban {pay['iban']} -> QR {q_iban}")
        pay["iban"] = q_iban


def structured_reference(d: Draft) -> None:
    """The payment reference is a structured creditor reference (27-digit QR reference or ISO 11649 RF)
    with valid check digits; a free-text message or an invoice number is not one."""
    pay = d.ex["payment"]
    ref = compact(pay["reference"]) if pay["reference"] else None
    q_ref = compact(d.qr.get("reference")) if d.qr and d.qr.get("reference") else None
    if ref and reference_ok(ref):
        pay["reference"] = ref
    elif q_ref and reference_ok(q_ref):
        d.note(f"reference {pay['reference']} -> QR {q_ref}")
        pay["reference"] = q_ref
    else:
        if pay["reference"]:
            d.note(f"reference {pay['reference']!r} is not a structured reference -> null")
        pay["reference"] = None


def swiss_uid(d: Draft) -> None:
    """The issuer UID is the Swiss enterprise number CHE-xxx.xxx.xxx, printed on the invoice, and not the
    buyer's own. A foreign VAT number is not it. Printed check-digit faults are kept (reason to refuse)."""
    uid, own = d.ex["issuer"]["uid"], d.buyer.uid_digits
    m = UID_RE.search(uid or "")
    if m and "".join(m.groups()) != own:
        if digits_in_text("".join(m.groups()), d.text):
            d.ex["issuer"]["uid"] = format_uid("".join(m.groups()))
            return
        d.note(f"uid {uid!r} does not occur in the text (not grounded)")
    found = printed_uids(d.text, exclude=own)
    if found:
        d.note(f"uid {uid!r} -> CHE number printed in the text")
        d.ex["issuer"]["uid"] = format_uid(found[0])
        return
    if uid:
        d.note(f"uid {uid!r} is not a Swiss UID and none is printed -> null")
    d.ex["issuer"]["uid"] = None


def slashed_zero_uid(d: Draft) -> None:
    """Some invoice fonts print a slashed zero, which OCR reads as 8 ('CHE-835.838.541' for 035.838.541).
    A scanned UID that fails its check digit takes the one reading with an 8 turned back into 0 that
    passes it, unless it is one digit from a registered company's UID: a misprint of a known company's
    number is a printed fault to refuse, not an OCR slip (all 11 faulty UIDs in the labelled data are)."""
    uid = d.ex["issuer"]["uid"]
    if not d.scanned or not uid or uid_valid(uid) is not False:
        return
    digits = re.sub(r"\D", "", uid)
    if any(sum(a != b for a, b in zip(digits, re.sub(r"\D", "", u or ""))) <= 1 for u, _ in d.registered):
        return
    fixed = {digits[:i] + "0" + digits[i + 1:] for i, c in enumerate(digits) if c == "8"}
    fixed = [f for f in fixed if uid_valid(f)]
    if len(fixed) == 1:
        d.note(f"uid {uid} -> {format_uid(fixed[0])} (slashed zero read as 8; check digit valid)")
        d.ex["issuer"]["uid"] = format_uid(fixed[0])


def currency_from_qr(d: Draft) -> None:
    if d.ex["currency"] is None and d.qr and d.qr.get("currency") in ("CHF", "EUR"):
        d.ex["currency"] = d.qr["currency"]
        d.note("currency from QR")


def printed_iban(d: Draft) -> None:
    """If the IBAN read fails mod-97, take a printed IBAN that passes it and differs only by OCR look-alikes
    or trailing characters. A printed faulty IBAN (no valid one close to it) stays as printed."""
    iban = d.ex["payment"]["iban"]
    if not iban or iban_ok(iban):
        return
    cands = printed_ibans(d.text)
    n = IBAN_LENGTH.get(iban[:2])
    if n and len(iban) > n and iban_ok(iban[:n]):
        cands.insert(0, iban[:n])
    best = max(cands, key=lambda c: difflib.SequenceMatcher(None, c, iban).ratio(), default=None)
    if best and difflib.SequenceMatcher(None, best, iban).ratio() >= IBAN_SIMILAR:
        d.note(f"iban {iban} -> {best} (printed, check digits valid)")
        d.ex["payment"]["iban"] = best


def the_printed_iban(d: Draft) -> None:
    """The model returned no IBAN, or something that is no IBAN of its country (a VAT number, a cut
    string: wrong length), while exactly one valid IBAN is printed: that one. A wrong-length reading
    cannot be a misprinted IBAN, so nothing printed as a fault is replaced."""
    iban = d.ex["payment"]["iban"]
    if iban and IBAN_LENGTH.get(iban[:2]) == len(iban):
        return
    found = set(printed_ibans(d.text))
    if len(found) == 1:
        new = found.pop()
        d.note(f"iban {iban} -> {new} (the one valid IBAN printed)")
        d.ex["payment"]["iban"] = new


def iban_grounded(d: Draft) -> None:
    """An IBAN printed nowhere (not in the text, not in the payment code) was made up (e.g. from the
    reference's digits): null, so a missing IBAN stays visible as a finding."""
    iban = d.ex["payment"]["iban"]
    q_iban = compact(d.qr.get("iban") or "") if d.qr else ""
    if iban and iban != q_iban and not iban_printed(iban, d.text, IBAN_SIMILAR):
        d.note(f"iban {iban} is printed nowhere (not grounded) -> null")
        d.ex["payment"]["iban"] = None


def completed_uid(d: Draft) -> None:
    """A UID printed but cut by OCR ('CHE-89187.193', 8 of 9 digits) is completed from the company records
    only if exactly one registered company has those digits in order AND the issuer's name."""
    if d.ex["issuer"]["uid"]:
        return
    name = (d.ex["issuer"].get("name") or "").lower()
    frags = {re.sub(r"\D", "", m.group(1)) for m in UID_FRAGMENT_RE.finditer(d.text)}
    frags = {f for f in frags if 7 <= len(f) <= 8}
    if not frags or not name:
        return
    hits = {u for u, n in d.registered for f in frags
            if is_subsequence(f, re.sub(r"\D", "", u))
            and difflib.SequenceMatcher(None, (n or "").lower(), name).ratio() >= NAME_SIMILAR}
    if len(hits) == 1:
        u = hits.pop()
        d.note(f"uid {u} completed from the company records (printed {sorted(frags)} with digits lost by OCR)")
        d.ex["issuer"]["uid"] = u


def reference_in_text(d: Draft) -> None:
    if d.ex["payment"]["reference"]:
        return
    ref = printed_reference(d.text)
    if ref:
        d.ex["payment"]["reference"] = ref
        d.note(f"reference {ref} printed in the text (check digits valid)")


def number_has_a_digit(d: Draft) -> None:
    """An invoice number always has a digit (all 400 labelled ones do): a reading without one is a label
    or a greeting ("NUMERO FATTURA", "Gentili Signori,"), not a number."""
    n = d.ex.get("number")
    if n is not None and not re.search(r"\d", n):
        d.note(f"number {n!r} has no digit -> null")
        d.ex["number"] = None


def number_after_label(d: Draft) -> None:
    """The model returned no invoice number: take the value printed right after an invoice-number label,
    if exactly one distinct value is (dates excluded)."""
    if d.ex.get("number") is not None:
        return
    vals = {m.group(1).strip(" .") for m in NUMBER_RE.finditer(d.text)}
    vals = {v for v in vals if not re.match(r"\d{1,2}[./]\d{1,2}[./]\d{2,4}$", v)}
    if len(vals) == 1:
        v = vals.pop()
        d.ex["number"] = v
        d.note(f"number {v!r} printed after an invoice-number label")


_GLUED_LABEL = re.compile(r"(?i)(?:invoice|rechnung|facture|fattura)\s*(?:no|nr|n|#)?[.:°#]?\s*")


def glued_number_label(d: Draft) -> None:
    """OCR glued the label to the number ("INV0ICEN0.2025-0027"): strip the label (O read as 0 allowed)
    when the rest is printed on its own."""
    n = d.ex.get("number")
    if not n:
        return
    m = _GLUED_LABEL.match(re.sub(r"0", "O", n[:14]).replace("O", "o"))
    if not m:
        return
    rest = n[m.end():].strip(" .:#")
    if rest and re.search(r"\d", rest) and re.search(r"(?<![\w/\-])" + re.escape(rest) + r"(?![\w/])", d.text):
        d.ex["number"] = rest
        d.note(f"number {n!r} -> {rest!r} (invoice-number label glued to it)")


def is_other_number(n: str, layout_text: str) -> bool:
    """n is printed right after an order, PO, delivery-note or customer label (and never after an
    invoice-number label) in the layout text, where a label and the value beside it belong together."""
    other = {m.group(1).strip(" .") for m in OTHER_NUMBER_RE.finditer(layout_text) if re.search(r"\d", m.group(1))}
    labelled = {m.group(1).strip(" .") for m in NUMBER_RE.finditer(layout_text)}
    return n in other and n not in labelled


# ------------------------------------------------------------------ VAT and amounts
def vat_summary(d: Draft) -> None:
    """VAT summary rows: kept if their bases add up to the subtotal (or bases + VAT to the total); else
    they are line items or misreads, and one row is formed from the VAT total read."""
    rows = [r for r in (d.raw.get("vat_rows") or []) if isinstance(r, dict) and r.get("base") is not None]
    st, tot = d.ex.get("subtotal"), d.ex.get("total")
    if rows and len(rows) <= MAX_VAT_ROWS:
        b = sum(r["base"] for r in rows)
        a = sum((r.get("amount") or 0) for r in rows)
        if (st and abs(b - st) <= max(1.0, 0.002 * st)) or (tot and abs(b + a - tot) <= SUMS_CLOSE):
            d.rows = rows
            return
    amount, rate = d.raw.get("vat_amount"), d.raw.get("vat_rate")
    if rate is not None and rate < 1:          # a fraction (0.081) -> percent
        rate = rate * 100
    if st and amount is not None:
        if rows:
            d.note(f"{len(rows)} VAT rows do not add up to the subtotal -> one row from the VAT total")
        d.rows = [{"rate_percent": rate, "base": st, "amount": amount}]
        return
    d.rows = rows if len(rows) <= MAX_VAT_ROWS else []


def subtotal_from_bases(d: Draft) -> None:
    """The subtotal read is one rate's base: if the sum of the bases closes subtotal + VAT = total and the
    reading does not, the sum is the net amount. If neither closes, the reading stays as printed."""
    st, tot = d.ex.get("subtotal"), d.ex.get("total")
    if not d.rows or tot is None or any(r.get("amount") is None for r in d.rows):
        return
    vat, bases = d.vat_total, round(sum(r["base"] for r in d.rows), 2)
    closes = lambda x: x is not None and abs(x + vat - tot) <= SUMS_CLOSE  # noqa: E731
    one_base = st is not None and len(d.rows) > 1 and any(abs(r["base"] - st) <= SAME_AMOUNT for r in d.rows)
    if one_base and not closes(st) and closes(bases):
        d.note(f"subtotal {st} -> {bases} (sum of VAT bases; subtotal + VAT = total)")
        d.ex["subtotal"] = bases


def skipped_vat_base(d: Draft) -> None:
    """The net read is one rate's base and a rate row was skipped: total - VAT - net is the skipped base,
    accepted only if that base is printed."""
    st, tot = d.ex.get("subtotal"), d.ex.get("total")
    vat = d.raw.get("vat_amount")
    if vat is None:
        vat = d.vat_total
    if st is None or tot is None or vat is None or not any(abs((r.get("base") or -1) - st) <= SAME_AMOUNT for r in d.rows):
        return
    gap = round(tot - vat - st, 2)
    if gap > SAME_AMOUNT and is_printed(gap, d.text):
        d.ex["subtotal"] = round(st + gap, 2)
        d.rows.append({"rate_percent": None, "base": gap, "amount": round(vat - sum((r.get("amount") or 0) for r in d.rows), 2)})
        d.note(f"subtotal {st} -> {d.ex['subtotal']} (skipped VAT base {gap} is printed)")


def printed_subtotal(d: Draft) -> None:
    """A subtotal printed nowhere is replaced by the sum of the VAT bases, if that sum is printed and
    closes subtotal + VAT = total; otherwise it stays (no number is invented)."""
    st, tot = d.ex.get("subtotal"), d.ex.get("total")
    if st is None or tot is None or is_printed(st, d.text) or not d.rows or d.vat_total is None:
        return
    bases = round(sum(r["base"] for r in d.rows), 2)
    if is_printed(bases, d.text) and abs(bases + d.vat_total - tot) <= SUMS_CLOSE:
        d.note(f"subtotal {st} is printed nowhere -> {bases} (sum of VAT bases, printed; + VAT = total)")
        d.ex["subtotal"] = bases


def subtotal_not_the_vat(d: Draft) -> None:
    """The amount read as subtotal is the VAT (a label beside the wrong column: "Net total 6'069.64"
    where 6'069.64 is the VAT): the sum of the VAT bases, when bases + VAT = total."""
    st, tot = d.ex.get("subtotal"), d.ex.get("total")
    vat = d.vat_total
    if st is None or tot is None or vat is None or not d.rows or abs(st - vat) >= SAME_AMOUNT:
        return
    bases = round(sum(r["base"] for r in d.rows), 2)
    if abs(bases - st) >= SAME_AMOUNT and abs(bases + vat - tot) <= SUMS_CLOSE:
        d.note(f"subtotal {st} is the VAT amount -> {bases} (sum of VAT bases; + VAT = total)")
        d.ex["subtotal"] = bases


def labelled_subtotal(d: Draft) -> None:
    """The subtotal is the amount printed next to a net-amount label, if exactly one distinct amount is
    (an amount equal to a VAT row's VAT is not a net amount)."""
    labelled = []
    for m in SUBTOTAL_RE.finditer(d.text):
        try:
            labelled.append(parse_amount(m.group(2)))
        except ValueError:
            pass
    vat_amounts = {round(r["amount"], 2) for r in d.rows if r.get("amount") is not None}
    labelled = sorted({x for x in labelled if round(x, 2) not in vat_amounts})
    if len(labelled) == 1 and d.ex.get("subtotal") != labelled[0]:
        d.note(f"subtotal {d.ex.get('subtotal')} -> {labelled[0]} (printed next to the subtotal label)")
        d.ex["subtotal"] = labelled[0]


def vat_column_slip(d: Draft) -> None:
    """'Subtotal 2'523.77 / VAT 8.1 % on 31'157.63': when the amount read as the subtotal is exactly the VAT
    on a printed base, the value column slipped by one row in the layout: the base is the subtotal and
    (rate, base, VAT) the VAT row. A subtotal that is merely wrong is never touched."""
    st = d.ex.get("subtotal")
    if st is None:
        return
    for m in VAT_ON_BASE_RE.finditer(d.text):
        rate = re.search(r"(\d{1,2}(?:[.,]\d{1,2})?)\s*%", m.group(0))
        try:
            r, base = float(rate.group(1).replace(",", ".")), parse_amount(m.group(1))
        except (ValueError, AttributeError):
            continue
        if base != st and abs(vat_of(base, r) - st) <= ROUNDED_VAT:
            d.note(f"subtotal {st} -> {base} ({st} is the {r}% VAT on the printed base {base})")
            d.ex["subtotal"] = base
            d.rows = [{"rate_percent": r, "base": base, "amount": st}]
            return


def printed_total(d: Draft) -> None:
    """The total must be printed (or be the QR-bill amount); a total printed nowhere becomes null."""
    tot = d.ex.get("total")
    q_amt = float(d.qr["amount"]) if d.qr and d.qr.get("amount") else None
    if tot is not None and not is_printed(tot, d.text) and (q_amt is None or abs(q_amt - tot) > SAME_AMOUNT):
        printed = total_line_amount(d)
        if printed is not None:
            d.note(f"total {tot} is printed nowhere; the one amount on a total line is {printed} -> {printed}")
            d.ex["total"] = printed
            return
        d.note(f"total {tot} is printed nowhere (not grounded) -> null")
        d.ex["total"] = None


DATE_IN_LINE_RE = re.compile(r"(?<![\d.,'])\d{1,2}[./-]\d{1,2}[./-]\d{2,4}(?![\d.,])")


def total_line_amount(d: Draft) -> float | None:
    """The one amount printed on the invoice's total lines, if exactly one is: the printed total.

    Used only when the model's total is printed nowhere (it computed one, e.g. subtotal + VAT on an invoice
    that prints a wrong total). A total line has a total label and no subtotal label; dates and amounts equal to
    the VAT amount are not totals. Two different amounts on total lines: no total is taken (null, as before)."""
    vat = {round(x, 2) for x in (d.vat_total, d.raw.get("vat_amount") if d.raw else None) if x is not None}
    found = set()
    for line in d.text.split("\n"):
        if not is_total_line(line):
            continue
        line = DATE_IN_LINE_RE.sub(" ", line)   # "À payer avant le 18.07.2024": a date is not an amount
        for m in re.finditer(AMOUNT, digits_view(line)):
            try:
                x = round(parse_amount(m.group(1)), 2)
            except ValueError:
                continue
            if x > 0 and not any(abs(x - v) < SAME_AMOUNT for v in vat):
                found.add(x)
    return found.pop() if len(found) == 1 else None


def is_total_line(line: str) -> bool:
    """A line with a total label that is not part of a subtotal label ("Net total", "Total excl. VAT")."""
    return bool(TOTAL_LINE_RE.search(SUBTOTAL_LABEL_RE.sub(" ", line)))


def total_not_the_subtotal(d: Draft) -> None:
    """A total equal to the subtotal (0% VAT) must itself be printed as a total: on a line with a total
    label, or as the QR-bill amount. Otherwise the model copied the net amount into a total the invoice
    does not print, and the total is null. (Totals that differ from the subtotal are not held to this:
    layouts often print the label and the amount on different rows.)"""
    tot, st = d.ex.get("total"), d.ex.get("subtotal")
    if tot is None or st is None or abs(tot - st) >= SAME_AMOUNT:
        return
    if d.qr and d.qr.get("amount") and abs(float(d.qr["amount"]) - tot) < SAME_AMOUNT:
        return
    if not any(is_printed(tot, line) for line in d.text.split("\n") if is_total_line(line)):
        d.note(f"total {tot} equals the subtotal and is printed only as a net amount -> null")
        d.ex["total"] = None


def _reconciles(rows, st, tot) -> bool:
    if not rows or tot is None:
        return False
    if any(r.get("base") is None or r.get("amount") is None or r.get("rate_percent") is None for r in rows):
        return False
    b, a = sum(r["base"] for r in rows), sum(r["amount"] for r in rows)
    rates_ok = all(abs(vat_of(r["base"], r["rate_percent"]) - r["amount"]) <= ROUNDED_VAT for r in rows)
    return rates_ok and abs(b + a - tot) <= SUMS_CLOSE and (st is None or abs(b - st) <= SUMS_CLOSE)


def reconciled_vat(d: Draft) -> None:
    """The VAT summary is the set of printed numbers that reconciles: one (base, VAT) pair per printed rate
    with VAT = rate x base, and bases + VAT = the printed total. Used only when the rows read do not
    reconcile, and only if exactly one printed set does: a misprinted VAT or total reconciles with
    nothing and stays visible as a finding."""
    st, tot = d.ex.get("subtotal"), d.ex.get("total")
    if tot is None or _reconciles(d.rows, st, tot):
        return
    nums = printed_amounts(d.text)
    printed_rates = [float(m.group(1).replace(",", ".")) for m in RATE_RE.finditer(d.text)]
    rates = sorted({r for r in printed_rates if 0 < r < MAX_RATE_PERCENT})
    zero_rate = 0.0 in printed_rates
    pairs = {r: [(b, vat_of(b, r)) for b in nums if b > 0 and vat_of(b, r) in nums] for r in rates}
    solutions = set()
    for k in (1, 2, 3):
        for rs in itertools.combinations([r for r in rates if pairs[r]], k):
            for combo in itertools.product(*(pairs[r] for r in rs)):
                rest = round(tot - sum(b + a for b, a in combo), 2)
                if abs(rest) <= SUMS_CLOSE:
                    solutions.add(tuple(zip(rs, combo)))
                elif zero_rate and rest > 0 and rest in nums:
                    solutions.add(tuple(zip(rs, combo)) + ((0.0, (rest, 0.0)),))
            if len(solutions) > 1:
                return                      # ambiguous: keep what was read
    if len(solutions) == 1:
        new = [{"rate_percent": r, "base": b, "amount": a} for r, (b, a) in solutions.pop()]
        d.note(f"VAT rows {[(r.get('rate_percent'), r.get('base'), r.get('amount')) for r in d.rows]} -> "
               f"{[(r['rate_percent'], r['base'], r['amount']) for r in new]} (the printed set that reconciles to the total)")
        d.rows = new
        subtotal_from_bases(d)              # the subtotal read may be one of the rows now found


def printed_currency(d: Draft) -> None:
    """The currency is the one the amounts are printed in, when the invoice prints only one."""
    found = [c for c, mark in CURRENCY_MARKS.items() if re.search(mark, d.text)]
    want = found[0] if len(found) == 1 else None
    if want and d.ex.get("currency") != want:
        d.note(f"currency {d.ex.get('currency')} -> {want} (amounts printed in {want})")
        d.ex["currency"] = want


# ------------------------------------------------------------------ dates and address
def name_in_one_cell(d: Draft) -> None:
    """A name copied across two cells of a row ("IJ   Industrieservice Jacoby S.à r.l.": logo initials,
    then the name) is the cell holding a legal form, else the longest cell."""
    name = d.ex["issuer"].get("name")
    if not name or ROW_GAP not in name:
        return
    cells = [c.strip() for c in name.split(ROW_GAP) if c.strip()]
    new = next((c for c in cells if LEGAL_FORM_RE.search(c)), max(cells, key=len))
    d.note(f"issuer name {name!r} -> {new!r} (one cell)")
    d.ex["issuer"]["name"] = new


def text_values_trimmed(d: Draft) -> None:
    """Text values carry no surrounding whitespace ("46\n" -> "46")."""
    def trim(o):
        for k, v in o.items():
            if isinstance(v, dict):
                trim(v)
            elif isinstance(v, str):
                o[k] = v.strip() or None
    trim(d.ex)


def name_with_legal_form(d: Draft) -> None:
    """The name read lacks its legal form (a logo prints "Telecom Bianchi", the letterhead "Telecom
    Bianchi S.p.A."): the name as printed with its legal form, if exactly one such is printed."""
    name = d.ex["issuer"].get("name")
    if not name or LEGAL_FORM_RE.search(name):
        return
    found = {m.group(0) for m in re.finditer(re.escape(name) + r",?[ \t]+" + LEGAL_FORM_RE.pattern, d.text)}
    if len(found) == 1:
        new = found.pop()
        d.note(f"issuer name {name!r} -> {new!r} (printed with its legal form)")
        d.ex["issuer"]["name"] = new


def legal_form(d: Draft) -> None:
    """A legal form misread by one accent ("Ruchet Precision Särl") is written as the form is printed."""
    name = d.ex["issuer"].get("name")
    if not name:
        return
    fixed = name
    for pat, form in LEGAL_FORM_MISREADS.items():
        fixed = re.sub(pat, form, fixed)
    if fixed != name:
        d.ex["issuer"]["name"] = fixed
        d.note(f"issuer name {name!r} -> {fixed!r} (legal form)")


def date_under_label(d: Draft) -> None:
    """A header table prints the date right under its label (geometry.dates_under_labels): that pairing
    outranks the model's, which reads the cells in text order. On 240 dev invoices it was right on all
    48 dates it found, 4 of which the model had taken from a neighbouring column."""
    for f, v in d.dates_by_position.items():
        if d.ex.get(f) != v:
            d.note(f"{f} {d.ex.get(f)} -> {v} (printed under its label)")
            d.ex[f] = v


def dated_at_place(d: Draft) -> None:
    """A letter dateline, the issuer's city then a date ('Kilkenny, 1 December 2025'), is the date the
    invoice was written: it outranks a supply or period date the model took instead. On the 400 labelled
    invoices the dateline was the issue date every time it was printed (102 invoices)."""
    city = d.ex["issuer"]["address"].get("city")
    if not city:
        return
    line = r"(?:^|[ \t]{2,})" + re.escape(city) + r",[ \t]+([^\n]{6,30}?)(?:[ \t]{2,}|$)"
    found = {ds[0] for m in re.finditer(line, d.text, re.M) if (ds := dates_in(m.group(1)))}
    if len(found) == 1 and d.ex.get("issued_on") not in found:
        new = found.pop()
        d.note(f"issued_on {d.ex.get('issued_on')} -> {new} (dated at {city})")
        d.ex["issued_on"] = new


def date_order(d: Draft) -> None:
    i, due = d.ex.get("issued_on"), d.ex.get("due_on")
    if i and due and due < i:
        d.ex["issued_on"], d.ex["due_on"] = due, i
        d.note("issued_on/due_on swapped (a due date never precedes the issue date)")


def due_from_term(d: Draft) -> None:
    if d.ex.get("due_on") or not d.ex.get("issued_on"):
        return
    m = TERM_RE.search(d.text)
    if m:
        d.ex["due_on"] = (dt.date.fromisoformat(d.ex["issued_on"]) + dt.timedelta(days=int(m.group(1)))).isoformat()
        d.note(f"due_on from term '{m.group(0)}'")


def house_number(d: Draft) -> None:
    a = d.ex["issuer"]["address"]
    if a.get("house_number") or not a.get("street"):
        return
    m = re.search(re.escape(a["street"]) + r"\s*,?\s*(\d{1,4}\s?[a-zA-Z]?)\b", d.text)
    if m:
        a["house_number"] = m.group(1).replace(" ", "")
        d.note("house_number found after the street in the text")


def zip_before_city(d: Draft) -> None:
    """The model returned no postcode: take the one printed right before the city ("L-2163 Luxemburg",
    "2163 Luxembourg" for a city read as "Luxemburg"), if exactly one distinct postcode is."""
    a = d.ex["issuer"]["address"]
    city = a.get("city")
    if a.get("zip") or not city:
        return
    found = {m.group(1) for m in re.finditer(r"(?<![\w-])(?:[A-Z]{1,2}-)?(\d{4,5})[ \t]+([A-Za-zÀ-ÿ'’.\-]+(?: [A-Za-zÀ-ÿ'’.\-]+)*)", d.text)
             if difflib.SequenceMatcher(None, m.group(2)[:len(city) + 2].lower(), city.lower()).ratio() >= CITY_SIMILAR
             or m.group(2).startswith(city)}
    if len(found) == 1:
        a["zip"] = found.pop()
        d.note(f"zip {a['zip']} printed before the city {city!r}")


def city_as_printed(d: Draft) -> None:
    """The city is kept as printed after the postcode, typos included. A printed typo repeats the same way
    on every address block; an OCR misread does not. So the spellings after the postcode vote, and the
    model's reading wins ties. A beginning of the city (a footer cut off at the page edge) does not vote."""
    a = d.ex["issuer"]["address"]
    z, city = a.get("zip"), a.get("city")
    if not z or not city:
        return
    votes = Counter()
    for m in re.finditer(r"(?<!\d)" + re.escape(z) + r"\s+([A-Za-zÀ-ÿ'’.\- ]+?)(?:\s{2,}|\s*[·|,•]|$)", d.text, re.M):
        cand = m.group(1).strip()
        if city.startswith(cand) and cand != city:      # cut off at the page edge, not a printed spelling
            continue
        if cand and difflib.SequenceMatcher(None, cand.lower(), city.lower()).ratio() >= CITY_SIMILAR:
            votes[cand] += 1
    if not votes:
        return
    best, n = votes.most_common(1)[0]
    if best != city and n > votes.get(city, 0):
        d.note(f"city {city!r} -> {best!r} (as printed after the postcode, {n}x)")
        a["city"] = best


RULES = (
    iban_from_qr, structured_reference, swiss_uid, slashed_zero_uid, currency_from_qr,       # identifiers vs QR payload
    vat_summary, subtotal_from_bases, skipped_vat_base,                    # VAT rows and net amount
    date_under_label, dated_at_place, date_order, printed_iban, the_printed_iban, iban_grounded, due_from_term, house_number,
    labelled_subtotal, vat_column_slip, printed_total, total_not_the_subtotal,   # amounts as printed
    reconciled_vat, printed_subtotal, subtotal_not_the_vat, completed_uid, reference_in_text, number_has_a_digit, number_after_label, glued_number_label,
    printed_currency, zip_before_city, city_as_printed, legal_form, name_in_one_cell, name_with_legal_form, text_values_trimmed,
)
