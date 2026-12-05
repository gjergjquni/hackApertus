"""The 9 rules found on train, applied to a case file. Used as the reference judge that the
Apertus Auditor is measured against, and as the source of the code veto (hard facts only)."""


def reference_findings(f: dict) -> list[str]:
    a, b, c, d, e, ar = (f[k] for k in ("A_printed_on_invoice", "B_check_digits", "C_vendor_master",
                                         "D_blacklist_hits", "E_payment_history", "F_arithmetic"))
    out = []
    if a["invoice_number"] is None: out.append("MISSING_NUMBER")
    if a["total"] is None: out.append("MISSING_TOTAL")
    if a["issuer_uid"] is None or a["issuer_uid_is_elsinores_own_uid"] == "yes": out.append("MISSING_ISSUER_UID")
    if a["iban"] is None: out.append("MISSING_IBAN")
    if b["iban_check_digit_valid"] == "no": out.append("IBAN_CHECK_DIGIT")
    if b["uid_check_digit_valid"] == "no": out.append("UID_CHECK_DIGIT")
    if d: out.append("BLACKLISTED")
    if c["uid_found_in_vendor_list"] == "no": out.append("UNKNOWN_VENDOR")
    if c["invoice_iban_equals_registered_iban"] == "no": out.append("IBAN_DIFFERS_FROM_REGISTERED")
    if any(v["uid"] != a["issuer_uid"] for v in c["vendors_registered_with_this_iban"]): out.append("IBAN_BELONGS_TO_OTHER_VENDOR")
    if e["same_invoice_number_already_paid"]: out.append("ALREADY_PAID")
    r = ar.get("total_over_subtotal")
    if r and r > 1.082: out.append("TOTAL_INFLATED")
    if ar["rows"]:
        gap = ar.get("total_minus_(subtotal_plus_vat)")  # absent when subtotal or total was not read
        if gap is not None and abs(float(gap)) > 0.02: out.append("VAT_NOT_ADDED_UP")
        if any(x["difference"] and abs(float(x["difference"])) > 0.02 for x in ar["rows"]): out.append("VAT_WRONG_AMOUNT")
    return out


HARD_VETO = {"BLACKLISTED", "ALREADY_PAID", "IBAN_CHECK_DIGIT", "UID_CHECK_DIGIT", "IBAN_BELONGS_TO_OTHER_VENDOR"}

# Payment controls: every finding above is verifiable by code alone (a lookup in the vendor master,
# blacklist or payment history, a check digit, a mandatory payment field that is absent, or
# arithmetic on the printed amounts). The guardrail blocks a payment on any of them (default,
# ELSINORE_VETO=controls); ELSINORE_VETO=hard blocks only on HARD_VETO. Code never approves a payment.
CONTROL_VETO = {"MISSING_NUMBER", "MISSING_TOTAL", "MISSING_ISSUER_UID", "MISSING_IBAN", "IBAN_CHECK_DIGIT",
                "UID_CHECK_DIGIT", "BLACKLISTED", "UNKNOWN_VENDOR", "IBAN_DIFFERS_FROM_REGISTERED",
                "IBAN_BELONGS_TO_OTHER_VENDOR", "ALREADY_PAID", "TOTAL_INFLATED", "VAT_NOT_ADDED_UP",
                "VAT_WRONG_AMOUNT"}
