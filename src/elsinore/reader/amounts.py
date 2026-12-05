"""Money as printed on Swiss and European invoices, and the tolerances used to compare it.

Accepted writings: 12'500.00, 12’500.00, 12 500,00, 12.500,00, 12,500.00, 12'500.- (whole francs).
"""

from __future__ import annotations

import re

# Tolerances (CHF/EUR). Named once so that every rule compares money the same way.
SAME_AMOUNT = 0.005      # two readings of one printed amount
ROUNDED_VAT = 0.011      # VAT = rate x base, rounded to the cent by the issuer
SUMS_CLOSE = 0.02        # subtotal + VAT = total (cent rounding on up to two lines)

AMOUNT = r"(\d{1,3}(?:[' ’.,\s]\d{3})*(?:[.,]\d{2}|\.[-–])|\d+(?:[.,]\d{2}|\.[-–]))"

# OCR look-alikes of digits. Applied only where a digit is required (amounts, IBAN digit positions).
OCR_DIGIT = str.maketrans({"O": "0", "o": "0", "D": "0", "l": "1", "I": "1", "|": "1", "S": "5", "B": "8", "g": "9"})


_NUMERIC_TOKEN = re.compile(r"[0-9OoDlI|SBg][0-9OoDlI|SBg'’.,\-–]*")


def digits_view(text: str) -> str:
    """The text with OCR look-alikes read as digits, only inside tokens that already hold a digit
    ("1O'5OO.00" -> "10'500.00"); words stay words, so the "l" of "Total" never joins the amount after it."""
    return _NUMERIC_TOKEN.sub(lambda m: m.group(0).translate(OCR_DIGIT) if re.search(r"\d", m.group(0)) else m.group(0),
                              text)


def parse_amount(s: str) -> float:
    """'12'500.-' -> 12500.0, '145.940,13' -> 145940.13. Raises ValueError if it is no amount."""
    s = re.sub(r"[' ’\s]", "", s)
    s = re.sub(r"\.[-–]$", ".00", s)
    if re.fullmatch(r"\d{1,3}(\.\d{3})+,\d{2}", s) or re.fullmatch(r"\d+,\d{2}", s):
        s = s.replace(".", "").replace(",", ".")
    return float(s.replace(",", ""))


def printed_amounts(text: str) -> set[float]:
    """Every amount printed in the text (OCR look-alikes read as digits)."""
    out = set()
    for m in re.finditer(AMOUNT, digits_view(text)):
        try:
            out.add(parse_amount(m.group(1)))
        except ValueError:
            pass
    return out


def is_printed(x: float | None, text: str) -> bool:
    """Grounding for amounts: x occurs in the text in some thousands/decimal writing."""
    if x is None:
        return False
    for m in re.finditer(AMOUNT, digits_view(text)):
        try:
            if abs(parse_amount(m.group(1)) - x) < SAME_AMOUNT:
                return True
        except ValueError:
            pass
    return False


def vat_of(base: float, rate_percent: float) -> float:
    return round(base * rate_percent / 100, 2)
