"""Build the case file the Apertus Auditor reasons over: facts with sources, no verdicts."""

from __future__ import annotations

import json

from .tools import (
    ELSINORE_UID,
    CompanyRecords,
    VatRow,
    iban_valid,
    norm_iban,
    norm_uid,
    uid_valid,
    vat_arithmetic,
)


def yn(b) -> str:
    return "unknown" if b is None else ("yes" if b else "no")


def build_case_file(ex: dict, db: CompanyRecords, vat_rows: list[VatRow] | None = None) -> dict:
    issuer = ex.get("issuer") or {}
    pay = ex.get("payment") or {}
    uid, iban, name = norm_uid(issuer.get("uid")), norm_iban(pay.get("iban")), issuer.get("name")

    by_uid = db.lookup_vendor_by_uid(uid) if uid else {"found": None, "vendor": None}
    vendor = by_uid["vendor"]
    iban_owners = db.find_vendors_by_iban(iban)
    history = db.payment_history(vendor["vendor_key"] if vendor else None, ex.get("number"))

    facts = {
        "A_printed_on_invoice": {
            "invoice_number": ex.get("number"),
            "issued_on": ex.get("issued_on"),
            "due_on": ex.get("due_on"),
            "currency": ex.get("currency"),
            "issuer_name": name,
            "issuer_uid": uid,
            "issuer_uid_is_elsinores_own_uid": yn(uid == ELSINORE_UID) if uid else "no uid printed",
            "iban": iban,
            "payment_reference": pay.get("reference"),
            "subtotal": ex.get("subtotal"),
            "total": ex.get("total"),
        },
        "B_check_digits": {
            "iban_check_digit_valid": yn(iban_valid(iban)) if iban else "no iban printed",
            "uid_check_digit_valid": yn(uid_valid(uid)) if uid else "no uid printed",
        },
        "C_vendor_master": {
            "uid_found_in_vendor_list": yn(by_uid["found"]) if uid else "no uid printed",
            "registered_name": (vendor or {}).get("name") or ("not recorded" if vendor else None),
            "registered_iban": (vendor or {}).get("iban") or ("not recorded" if vendor else None),
            "invoice_iban_equals_registered_iban": (
                yn(norm_iban(vendor["iban"]) == iban) if vendor and vendor.get("iban") and iban else "cannot compare"
            ),
            "vendors_registered_with_this_iban": [
                {"vendor_key": v["vendor_key"], "uid": v["uid"], "name": v["name"]} for v in iban_owners
            ],
            "similar_registered_names": [
                {"similarity": s["similarity"], "uid": s["vendor"]["uid"], "name": s["vendor"]["name"]}
                for s in db.search_vendors_by_name(name)
            ],
        },
        "D_blacklist_hits": db.check_blacklist(name=name, uid=uid, iban=iban),
        "E_payment_history": {
            "paid_invoices_on_record_for_vendor": history.get("count", 0),
            "same_invoice_number_already_paid": history.get("exact_number_match", []),
            "same_number_ignoring_punctuation": history.get("same_digits_match", []),
            "recent_paid_invoices": history.get("recent", []),
        },
        "F_arithmetic": vat_arithmetic(ex.get("subtotal"), ex.get("total"), vat_rows or []),
    }
    return facts


def render(facts: dict) -> str:
    return json.dumps(facts, ensure_ascii=False, indent=1, default=str)
