"""Deterministic tools that Apertus calls (or whose results it reads) while auditing an invoice.

Every function returns plain facts with their source. None of them returns a verdict:
judging what the facts mean under the payment policy is Apertus's job.
"""

from __future__ import annotations

import re
import sqlite3
import unicodedata
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from difflib import SequenceMatcher
from functools import cached_property

from .settings import BUYER  # noqa: E402

ELSINORE_UID = BUYER.uid  # the buyer's own UID, printed on most invoices as the customer's


# ---------------------------------------------------------------- normalization
def norm_iban(iban: str | None) -> str | None:
    return re.sub(r"\s+", "", iban).upper() if iban else None


def norm_uid(uid: str | None) -> str | None:
    if not uid:
        return None
    digits = re.sub(r"\D", "", uid)
    if len(digits) != 9:
        return uid.strip()
    return f"CHE-{digits[:3]}.{digits[3:6]}.{digits[6:]}"


def norm_name(name: str | None) -> str:
    if not name:
        return ""
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]", "", s)


def norm_number(num: str | None) -> str:
    """Invoice number reduced to its digits and letters, for near-duplicate search."""
    return re.sub(r"[^0-9a-z]", "", (num or "").lower())


# ---------------------------------------------------------------- checksums
def iban_valid(iban: str | None) -> bool | None:
    iban = norm_iban(iban)
    if not iban:
        return None
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{10,30}", iban):
        return False
    rearranged = iban[4:] + iban[:4]
    return int("".join(str(int(c, 36)) for c in rearranged)) % 97 == 1


def uid_valid(uid: str | None) -> bool | None:
    """Swiss UID check digit (mod 11, weights 5 4 3 2 7 6 5 4)."""
    digits = re.sub(r"\D", "", uid or "")
    if not uid:
        return None
    if len(digits) != 9:
        return False
    weights = [5, 4, 3, 2, 7, 6, 5, 4]
    check = 11 - sum(int(d) * w for d, w in zip(digits[:8], weights)) % 11
    if check == 11:
        check = 0
    return check != 10 and check == int(digits[8])


# ---------------------------------------------------------------- money
def money(x) -> Decimal | None:
    return None if x is None else Decimal(str(x)).quantize(Decimal("0.01"), ROUND_HALF_UP)


@dataclass
class VatRow:
    rate_percent: float | None
    base: float | None
    amount: float | None


def vat_arithmetic(subtotal, total, vat_rows: list[VatRow]) -> dict:
    """Exact sums over what the invoice prints. Reports differences, decides nothing."""
    st, tt = money(subtotal), money(total)
    out: dict = {"subtotal": str(st), "total": str(tt), "rows": []}
    vat_sum = Decimal("0.00")
    for r in vat_rows:
        base, amt = money(r.base), money(r.amount)
        expected = (
            money(Decimal(str(r.base)) * Decimal(str(r.rate_percent)) / 100)
            if r.base is not None and r.rate_percent is not None
            else None
        )
        out["rows"].append(
            {
                "rate_percent": r.rate_percent,
                "base": str(base),
                "printed_vat": str(amt),
                "base_x_rate": str(expected),
                "difference": str(amt - expected) if amt is not None and expected is not None else None,
            }
        )
        if amt is not None:
            vat_sum += amt
    out["sum_printed_vat"] = str(vat_sum)
    if st is not None and tt is not None:
        out["subtotal_plus_vat"] = str(st + vat_sum)
        out["total_minus_(subtotal_plus_vat)"] = str(tt - (st + vat_sum))
        out["total_over_subtotal"] = round(float(tt / st), 4) if st else None
    return out


# ---------------------------------------------------------------- database tools
class CompanyRecords:
    """Read-only view of elsinore.sqlite. Missing database values are reported as unknown."""

    def __init__(self, path: str):
        self.db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        self.db.row_factory = sqlite3.Row

    @cached_property
    def _vendors(self) -> list[dict]:
        return [dict(r) for r in self.db.execute("SELECT * FROM vendors")]

    @cached_property
    def _blacklist(self) -> list[dict]:
        return [dict(r) for r in self.db.execute("SELECT * FROM blacklist")]

    def lookup_vendor_by_uid(self, uid: str | None) -> dict:
        uid = norm_uid(uid)
        hits = [v for v in self._vendors if v["uid"] == uid]
        return {"query_uid": uid, "found": bool(hits), "vendor": hits[0] if hits else None}

    def find_vendors_by_iban(self, iban: str | None) -> list[dict]:
        iban = norm_iban(iban)
        return [v for v in self._vendors if iban and norm_iban(v["iban"]) == iban]

    def search_vendors_by_name(self, name: str | None, top: int = 3) -> list[dict]:
        q = norm_name(name)
        scored = [
            (round(SequenceMatcher(None, q, norm_name(v["name"])).ratio(), 3), v)
            for v in self._vendors
            if v["name"]
        ]
        scored.sort(key=lambda t: -t[0])
        return [{"similarity": s, "vendor": v} for s, v in scored[:top] if s >= 0.6]

    def check_blacklist(self, name=None, uid=None, iban=None) -> list[dict]:
        uid, iban, n = norm_uid(uid), norm_iban(iban), norm_name(name)
        hits = []
        for b in self._blacklist:
            matched = [
                k
                for k, ok in (
                    ("uid", uid and b["uid"] == uid),
                    ("iban", iban and norm_iban(b["iban"]) == iban),
                    ("name", n and norm_name(b["name"]) == n),
                )
                if ok
            ]
            if matched:
                hits.append({"matched_on": matched, **b})
        return hits

    def payment_history(self, vendor_key: int | None, invoice_number: str | None = None) -> dict:
        if vendor_key is None:
            return {"vendor_key": None, "invoices": []}
        rows = [
            dict(r)
            for r in self.db.execute(
                "SELECT invoice_number, issued_on, total, currency, paid_on FROM paid_invoices "
                "WHERE vendor_key = ? ORDER BY issued_on",
                (vendor_key,),
            )
        ]
        q = norm_number(invoice_number)
        return {
            "vendor_key": vendor_key,
            "count": len(rows),
            "exact_number_match": [r for r in rows if r["invoice_number"] == invoice_number],
            "same_digits_match": [r for r in rows if q and norm_number(r["invoice_number"]) == q],
            "recent": rows[-5:],
        }
