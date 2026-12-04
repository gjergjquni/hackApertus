"""Turn a case file into numbered evidence lines (E1, E2, ...) that the Auditor must cite.

Numbering is shuffled per sample (seeded) during training-data generation so the model cannot
learn "E7 is always the blacklist"; it has to read the line. At inference the order is fixed.
"""

from __future__ import annotations

import json
import random

# which case-file facts each checklist question needs (used to verify citations)
REQUIRED = {
    "q1_complete": ["A_printed_on_invoice.invoice_number", "A_printed_on_invoice.total",
                    "A_printed_on_invoice.iban", "A_printed_on_invoice.issuer_uid",
                    "A_printed_on_invoice.issuer_uid_is_elsinores_own_uid"],
    "q2_identifiers_valid": ["B_check_digits.iban_check_digit_valid", "B_check_digits.uid_check_digit_valid"],
    "q3_known_vendor": ["C_vendor_master.uid_found_in_vendor_list"],
    "q4_not_blacklisted": ["D_blacklist_hits"],
    "q5_bank_details_trusted": ["C_vendor_master.invoice_iban_equals_registered_iban",
                                "C_vendor_master.vendors_registered_with_this_iban"],
    "q6_not_already_paid": ["E_payment_history.same_invoice_number_already_paid",
                            "E_payment_history.same_number_ignoring_punctuation"],
    "q7_amounts_add_up": ["F_arithmetic"],
}


def evidence_lines(case: dict, seed: int | None = None) -> list[dict]:
    lines = []
    for section, body in case.items():
        if isinstance(body, dict) and section != "F_arithmetic":
            for k, v in body.items():
                lines.append({"path": f"{section}.{k}", "value": v})
        else:
            lines.append({"path": section, "value": body})
    if seed is not None:
        random.Random(seed).shuffle(lines)
    for i, line in enumerate(lines, 1):
        line["id"] = f"E{i}"
    return lines


def render_evidence(lines: list[dict]) -> str:
    return "\n".join(
        f"{l['id']} | {l['path'].split('.', 1)[-1]} = {json.dumps(l['value'], ensure_ascii=False, default=str)}"
        for l in lines
    )


def ids_for(lines: list[dict], paths: list[str]) -> set[str]:
    return {l["id"] for l in lines if l["path"] in paths}
