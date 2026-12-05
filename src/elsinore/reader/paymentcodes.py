"""Machine-readable payment codes printed on invoices, decoded to one common shape:
{"standard", "iban", "creditor": {"name", ...}, "amount", "currency", "reference_type", "reference", "message"}.

* Swiss QR-bill ("SPC", SIX Swiss Payment Standards): parsed by invoice.qrbill.
* EPC QR code ("BCD", European Payments Council EPC069-12, the SEPA credit-transfer QR): lines
  BCD / version / encoding / SCT / BIC / beneficiary name / IBAN / "EUR123.45" / purpose /
  structured reference (RF) / free text / note.
Both are exact (no OCR involved), so they outrank any reading of the printed text.
"""

from __future__ import annotations

import re

from invoice.qrbill import parse as parse_swiss_qr


def parse_epc(payload: str) -> dict | None:
    f = payload.replace("\r\n", "\n").split("\n")
    if len(f) < 7 or f[0].strip() != "BCD" or f[3].strip() != "SCT":
        return None
    f += [""] * (12 - len(f))
    m = re.fullmatch(r"([A-Z]{3})(\d+(?:\.\d{1,2})?)", f[7].strip())
    ref = f[9].strip() or None
    return {
        "standard": "EPC QR (SEPA)",
        "iban": re.sub(r"\s", "", f[6]) or None,
        "creditor": {"name": f[5].strip() or None, "bic": f[4].strip() or None},
        "amount": m.group(2) if m else None,
        "currency": m.group(1) if m else None,
        "reference_type": "SCOR" if ref else "NON",
        "reference": ref,
        "message": f[10].strip() or None,
    }


def parse_payment_code(payload: str) -> dict | None:
    q = parse_swiss_qr(payload)
    if q:
        return q
    return parse_epc(payload)
