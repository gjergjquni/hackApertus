"""Payment identifiers and their standards: IBAN (ISO 13616, mod-97), Swiss enterprise UID
(CHE-xxx.xxx.xxx, mod-11) and structured creditor references (QR reference mod-10, ISO 11649 RF).

The check-digit functions themselves live in invoice.checks (shared with the rest of the code base);
this module adds what reading needs: finding identifiers in text and undoing OCR look-alikes, only in
positions where the standard requires a digit.
"""

from __future__ import annotations

import difflib
import re

from invoice.checks import compact, iban_ok, reference_ok

from .amounts import OCR_DIGIT

# ------------------------------------------------------------------ IBAN
IBAN_RE = re.compile(r"\b([A-Z]{2}\s?\d{2}(?:\s?[0-9A-Z]{1,4}){3,8})")  # last group may be 1 char

# IBAN length per country (ISO 13616 / SWIFT IBAN registry).
IBAN_LENGTH = {
    "AD": 24, "AE": 23, "AL": 28, "AT": 20, "AZ": 28, "BA": 20, "BE": 16, "BG": 22, "BH": 22, "BR": 29,
    "BY": 28, "CH": 21, "CR": 22, "CY": 28, "CZ": 24, "DE": 22, "DK": 18, "DO": 28, "EE": 20, "EG": 29,
    "ES": 24, "FI": 18, "FO": 18, "FR": 27, "GB": 22, "GE": 22, "GI": 23, "GL": 18, "GR": 27, "GT": 28,
    "HR": 21, "HU": 28, "IE": 22, "IL": 23, "IQ": 23, "IS": 26, "IT": 27, "JO": 30, "KW": 30, "KZ": 20,
    "LB": 28, "LC": 32, "LI": 21, "LT": 20, "LU": 20, "LV": 21, "MC": 27, "MD": 24, "ME": 22, "MK": 19,
    "MR": 27, "MT": 31, "MU": 30, "NL": 18, "NO": 15, "PK": 24, "PL": 28, "PS": 29, "PT": 25, "QA": 29,
    "RO": 24, "RS": 22, "SA": 24, "SC": 31, "SE": 24, "SI": 19, "SK": 24, "SM": 27, "ST": 25, "SV": 28,
    "TL": 23, "TN": 24, "TR": 26, "UA": 29, "VA": 22, "VG": 24, "XK": 20,
}

# Countries whose account part (BBAN) is digits only (registry formats "n"; CH/LI are formally
# "5n12c" but Swiss account numbers are issued in digits).
DIGIT_BBAN = {"AT", "BA", "BE", "CH", "CZ", "DE", "DK", "EE", "ES", "FI", "FO", "GL", "HR", "HU", "IL", "IS",
              "LI", "LT", "ME", "NO", "PL", "PT", "RS", "SE", "SI", "SK", "TN"}
# Countries whose BBAN is a check letter (CIN) followed by digits.
CIN_THEN_DIGITS = {"IT", "SM"}
# Countries whose BBAN is a 4-letter bank code (the BIC's first 4 letters) followed by digits.
BANK_LETTERS_THEN_DIGITS = {"IE", "GB", "NL"}
OCR_LETTER = str.maketrans({"0": "O", "1": "I", "5": "S", "8": "B", "6": "G"})


def ocr_iban(c: str) -> str:
    """Undo OCR look-alikes where the IBAN format fixes the character class: O->0, l->1, ... where it
    requires a digit; 0->O, 8->B, ... in a bank code that must be letters (IE, GB, NL)."""
    head = c[:2] + c[2:4].translate(OCR_DIGIT)
    if c[:2] in DIGIT_BBAN:
        return head + c[4:].translate(OCR_DIGIT)
    if c[:2] in CIN_THEN_DIGITS:
        return head + c[4] + c[5:].translate(OCR_DIGIT)
    if c[:2] in BANK_LETTERS_THEN_DIGITS:
        return head + c[4:8].translate(OCR_LETTER) + c[8:].translate(OCR_DIGIT)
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


def iban_printed(iban: str, text: str, similar: float) -> bool:
    """Grounding: some string printed in the text that starts like an IBAN (an IBAN country code and two
    digits; never "RF", the structured-reference prefix) is at least `similar` alike to the IBAN, spaces
    ignored, OCR misreads tolerated."""
    t = re.sub(r"\s", "", text).upper()
    for m in re.finditer(r"([A-Z]{2})\d{2}", t):
        if m.group(1) in IBAN_LENGTH:
            w = t[m.start():m.start() + len(iban)]
            if difflib.SequenceMatcher(None, iban, w).ratio() >= similar:
                return True
    return False


# ------------------------------------------------------------------ Swiss UID
UID_RE = re.compile(r"CHE[\s\-\.]*(\d{3})[\s\.\-,]*(\d{3})[\s\.\-,]*(\d{3})")
UID_FRAGMENT_RE = re.compile(r"CHE[\s\-.:]*([\d.\s\-]{7,14})")


def format_uid(digits: str) -> str:
    return f"CHE-{digits[:3]}.{digits[3:6]}.{digits[6:]}"


def digits_in_text(digits: str, text: str) -> bool:
    """Grounding of a UID: its digits follow a "CHE" printed in the text (within the next 24 characters;
    separators and OCR look-alikes ignored). Anywhere in the text's digits is not enough: a long payment
    reference holds almost any 9-digit run."""
    for m in re.finditer(r"CHE", text):
        if digits in re.sub(r"\D", "", text[m.end():m.end() + 24].translate(OCR_DIGIT)):
            return True
    return False


def printed_uids(text: str, exclude: str) -> list[str]:
    """Swiss UIDs printed in the text (as 9 digits), in order, without the buyer's own."""
    return [d for d in ("".join(m.groups()) for m in UID_RE.finditer(text)) if d != exclude]


def is_subsequence(short: str, long: str) -> bool:
    it = iter(long)
    return all(ch in it for ch in short)


# ------------------------------------------------------------------ structured references
REFERENCE_RE = re.compile(r"RF\d{2}(?:[ \t]{0,3}[0-9A-Z]{1,4}){1,7}|\d{2}(?:[ \t]{0,3}\d{5}){5}")  # one line


_RF_HEAD = re.compile(r"RF\d{2}(?:[ \t]{1,3}[0-9A-Z]{1,4}(?![0-9A-Z]))*")
_GROUP = re.compile(r"(?<![\w\-.])[0-9A-Z]{1,4}(?![\w\-.])")


def _leading_groups(cell: str) -> list[str]:
    """The contiguous 1-4 character groups a cell starts with ("3495 0993 Web" -> ["3495", "0993"])."""
    groups, end = [], 0
    for g in _GROUP.finditer(cell):
        if cell[end:g.start()].strip(" "):
            break
        groups.append(g.group(0))
        end = g.end()
    return groups


def wrapped_rf_references(text: str) -> list[str]:
    """RF references broken across lines ("Causale: RF71 0352 4150" / "6555"): the groups on the reference's
    line plus the first 1-4 groups that start the next line, or start one of its cells (multi-column
    layouts print the continuation under the reference, beside other text). Few candidates per
    reference, so the mod-97 check is meaningful; only valid ones are returned."""
    lines = text.split("\n")
    out = []
    for k, line in enumerate(lines[:-1]):
        for m in _RF_HEAD.finditer(line):
            head = compact(m.group(0))
            for cell in re.split(r" {3,}|\t", lines[k + 1].strip()):
                groups = _leading_groups(cell.strip())
                for j in range(1, min(4, len(groups)) + 1):
                    c = head + "".join(groups[:j])
                    if len(c) <= 25 and reference_ok(c):
                        out.append(c)
    return out


def printed_reference(text: str) -> str | None:
    """The longest structured reference printed in the text whose check digits are valid; else one wrapped
    across two lines."""
    for m in sorted(REFERENCE_RE.finditer(text), key=lambda m: -len(m.group(0))):
        c = compact(m.group(0))
        if reference_ok(c):
            return c
    wrapped = sorted(set(wrapped_rf_references(text)), key=len, reverse=True)
    return wrapped[0] if wrapped else None
