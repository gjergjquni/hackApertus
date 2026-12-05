"""Payment identifiers and their standards: IBAN (ISO 13616, mod-97), Swiss enterprise UID
(CHE-xxx.xxx.xxx, mod-11) and structured creditor references (QR reference mod-10, ISO 11649 RF).

The check-digit functions themselves live in invoice.checks (shared with the rest of the code base);
this module adds what reading needs: finding identifiers in text and undoing OCR look-alikes, only in
positions where the standard requires a digit.
"""

from __future__ import annotations

import re

from invoice.checks import compact, iban_ok, reference_ok

from .amounts import OCR_DIGIT

# ------------------------------------------------------------------ IBAN
IBAN_RE = re.compile(r"\b([A-Z]{2}\s?\d{2}(?:\s?[0-9A-Z]{2,4}){3,8})")

# IBAN length per country (ISO 13616 registry; the countries of European vendors).
IBAN_LENGTH = {"CH": 21, "LI": 21, "DE": 22, "AT": 20, "FR": 27, "IT": 27, "SM": 27, "BE": 16, "NL": 18,
               "LU": 20, "IE": 22, "PT": 25, "GR": 27, "ES": 24, "FI": 18, "GB": 22, "MC": 27}

# Countries whose account part (BBAN) is written in digits only.
DIGIT_BBAN = {"CH", "LI", "DE", "AT", "BE", "PT", "FI", "ES"}
# Countries whose BBAN is a check letter (CIN) followed by digits.
CIN_THEN_DIGITS = {"IT", "SM"}


def ocr_iban(c: str) -> str:
    """Undo OCR look-alikes (O->0, l->1, ...) only where the IBAN format requires a digit."""
    head = c[:2] + c[2:4].translate(OCR_DIGIT)
    if c[:2] in DIGIT_BBAN:
        return head + c[4:].translate(OCR_DIGIT)
    if c[:2] in CIN_THEN_DIGITS:
        return head + c[4] + c[5:].translate(OCR_DIGIT)
    return head + c[4:]


def printed_ibans(text: str) -> list[str]:
    """IBANs printed in the text that pass mod-97, as printed or after undoing OCR look-alikes."""
    out = []
    for m in IBAN_RE.finditer(text):
        c = compact(m.group(1))
        n = IBAN_LENGTH.get(c[:2])
        if n and len(c) >= n:
            c = c[:n]
            out += [x for x in (c, ocr_iban(c)) if iban_ok(x)]
    return out


# ------------------------------------------------------------------ Swiss UID
UID_RE = re.compile(r"CHE[\s\-\.]*(\d{3})[\s\.\-,]*(\d{3})[\s\.\-,]*(\d{3})")
UID_FRAGMENT_RE = re.compile(r"CHE[\s\-.:]*([\d.\s\-]{7,14})")


def format_uid(digits: str) -> str:
    return f"CHE-{digits[:3]}.{digits[3:6]}.{digits[6:]}"


def digits_in_text(digits: str, text: str) -> bool:
    """Grounding: the digit sequence occurs in the text (separators and OCR look-alikes ignored)."""
    return digits in re.sub(r"\D", "", text.translate(OCR_DIGIT))


def printed_uids(text: str, exclude: str) -> list[str]:
    """Swiss UIDs printed in the text (as 9 digits), in order, without the buyer's own."""
    return [d for d in ("".join(m.groups()) for m in UID_RE.finditer(text)) if d != exclude]


def is_subsequence(short: str, long: str) -> bool:
    it = iter(long)
    return all(ch in it for ch in short)


# ------------------------------------------------------------------ structured references
REFERENCE_RE = re.compile(r"RF\d{2}(?:\s{0,3}[0-9A-Z]{1,4}){1,7}|\d{2}(?:\s{0,3}\d{5}){5}")


def printed_reference(text: str) -> str | None:
    """The longest structured reference printed in the text whose check digits are valid."""
    for m in sorted(REFERENCE_RE.finditer(text), key=lambda m: -len(m.group(0))):
        c = compact(m.group(0))
        if reference_ok(c):
            return c
    return None
