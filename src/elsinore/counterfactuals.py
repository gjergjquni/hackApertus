"""Training-only counterfactual invoices for the Auditor.

Each mutation changes ONE underlying printed fact on a copy of a real training invoice, then the
whole case file is recomputed from scratch by the deterministic tools (lookups, checksums, sums),
so every dependent fact stays consistent. Labels for mutated cases come from executing the frozen
policy on the recomputed case file; real invoices keep their gold label.

About half the mutations are deliberately IRRELEVANT (typo in the name, no reference, different
address, reordered facts): the label must not change. That is what stops the student from
learning "anything modified means not_pay".
"""

from __future__ import annotations

import copy
import csv
import json
import random
import re
from decimal import Decimal

from .casefile import build_case_file
from .reference_policy import reference_findings
from .tools import ELSINORE_UID, CompanyRecords, VatRow, iban_valid, uid_valid

STANDARD_RATES = [8.1, 2.6, 3.8, 0.0]


# ------------------------------------------------------------------ VAT rows for real invoices
def load_vat_evidence(path: str) -> dict:
    with open(path, newline="", encoding="utf-8") as f:
        return {r["id"]: r for r in csv.DictReader(f)}


def vat_rows_for(inv_id: str, ex: dict, vat_evidence: dict) -> list[VatRow]:
    """Rows as the invoice prints them. Train invoices with a known arithmetic error use the values
    read from the PDF; the others get one row derived from subtotal and total (rate snapped to a
    Swiss rate, or left unknown when it matches none, e.g. mixed-rate invoices)."""
    st, tt = ex.get("subtotal"), ex.get("total")
    ev = vat_evidence.get(inv_id)
    if ev and ev["printed_vat_sum"]:
        base = float(ev["printed_net"])
        if ev["error_class"] == "D_line_item":
            base = 5366.65 if inv_id == "doc-15407651d6ed" else base  # VAT bases as printed
        return [VatRow(8.1, base, float(ev["printed_vat_sum"]))]
    if st in (None, 0) or tt is None:
        return []
    r = (Decimal(str(tt)) / Decimal(str(st)) - 1) * 100
    amount = round(tt - st, 2)
    rate = next((x for x in STANDARD_RATES
                 if abs(float(Decimal(str(st)) * Decimal(str(x)) / 100) - amount) <= 0.02), None)
    if rate is None:  # mixed rates or rounding we cannot reconstruct: give no rows, decide nothing from them
        return []
    return [VatRow(rate, st, amount)]


# ------------------------------------------------------------------ mutations
def _swap_chars(s: str, rng: random.Random) -> str:
    if len(s) < 4:
        return s + "e"
    i = rng.randrange(1, len(s) - 2)
    return s[:i] + s[i + 1] + s[i] + s[i + 2:]


def _break_check_digit(v: str, rng: random.Random) -> str:
    digits = [i for i, c in enumerate(v) if c.isdigit() and i > 4]
    i = rng.choice(digits)
    return v[:i] + str((int(v[i]) + rng.randrange(1, 9)) % 10) + v[i + 1:]


def _fresh_uid(rng: random.Random, db: CompanyRecords) -> str:
    known = {v["uid"] for v in db._vendors} | {b["uid"] for b in db._blacklist}
    while True:
        d = [rng.randrange(10) for _ in range(8)]
        w = [5, 4, 3, 2, 7, 6, 5, 4]
        c = 11 - sum(a * b for a, b in zip(d, w)) % 11
        c = 0 if c == 11 else c
        if c == 10:
            continue
        s = "".join(map(str, d + [c]))
        uid = f"CHE-{s[:3]}.{s[3:6]}.{s[6:]}"
        if uid not in known:
            return uid


def mutations(ex: dict, rows: list[VatRow], db: CompanyRecords, rng: random.Random):
    """Yield (mutation_id, kind, new_extraction, new_vat_rows). kind: decisive | irrelevant."""
    issuer, pay = ex["issuer"], ex["payment"]
    vendor = db.lookup_vendor_by_uid(issuer.get("uid"))["vendor"]

    def m(fn):
        e = copy.deepcopy(ex)
        r = copy.deepcopy(rows)
        out = fn(e, r)
        return e, (out if out is not None else r)

    # -- irrelevant: the label must stay the same
    if issuer.get("name"):
        yield "name_typo", "irrelevant", *m(lambda e, r: e["issuer"].__setitem__("name", _swap_chars(e["issuer"]["name"], rng)))
    if pay.get("reference"):
        yield "no_reference", "irrelevant", *m(lambda e, r: e["payment"].__setitem__("reference", None))
    yield "other_address", "irrelevant", *m(lambda e, r: e["issuer"]["address"].update(
        {"street": rng.choice(["Hauptstrasse", "Rue du Lac", "Via Cantonale"]), "house_number": str(rng.randrange(1, 200))}))
    if ex.get("due_on"):
        yield "later_due_date", "irrelevant", *m(lambda e, r: e.__setitem__("due_on", e["due_on"][:8] + "28"))

    # -- decisive: the policy may change the label (the executed policy decides)
    if pay.get("iban"):
        yield "iban_check_digit", "decisive", *m(lambda e, r: e["payment"].__setitem__("iban", _break_check_digit(pay["iban"].replace(" ", ""), rng)))
        others = [v for v in db._vendors if v.get("iban") and v["uid"] != issuer.get("uid")]
        if others:
            yield "iban_of_other_vendor", "decisive", *m(lambda e, r: e["payment"].__setitem__("iban", rng.choice(others)["iban"]))
        yield "iban_missing", "decisive", *m(lambda e, r: e["payment"].__setitem__("iban", None))
    if issuer.get("uid"):
        yield "uid_unregistered", "decisive", *m(lambda e, r: e["issuer"].__setitem__("uid", _fresh_uid(rng, db)))
        yield "uid_is_elsinore", "decisive", *m(lambda e, r: e["issuer"].__setitem__("uid", ELSINORE_UID))
        yield "uid_check_digit", "decisive", *m(lambda e, r: e["issuer"].__setitem__("uid", _break_check_digit(issuer["uid"], rng)))
    bl = db._blacklist
    if bl:
        b = rng.choice(bl)
        if b.get("uid"):
            yield "uid_blacklisted", "decisive", *m(lambda e, r: e["issuer"].__setitem__("uid", b["uid"]))
    if vendor:
        hist = db.payment_history(vendor["vendor_key"])["recent"]
        if hist:
            yield "number_already_paid", "decisive", *m(lambda e, r: e.__setitem__("number", rng.choice(hist)["invoice_number"]))
    if ex.get("number"):
        yield "number_missing", "decisive", *m(lambda e, r: e.__setitem__("number", None))
    if ex.get("total") and ex.get("subtotal"):
        yield "total_decimal_shift", "decisive", *m(lambda e, r: e.__setitem__("total", round(e["total"] * 10, 2)))
        if rows and rows[0].rate_percent:
            def vat_not_added(e, r):
                e["total"] = e["subtotal"]
            yield "vat_not_added", "decisive", *m(vat_not_added)

            def wrong_vat(e, r):
                wrong = rng.choice([x for x in (2.6, 3.8) if x != r[0].rate_percent])
                r[0].amount = round(r[0].base * wrong / 100, 2)
                e["total"] = round(e["subtotal"] + r[0].amount, 2)
            yield "vat_wrong_amount", "decisive", *m(wrong_vat)


def repairs(ex: dict, rows: list[VatRow], findings: list[str], db: CompanyRecords, rng: random.Random):
    """Fix the one problem a not_pay invoice has, so the policy label can flip to pay.
    Gives the student pay examples that look like rejected ones except for the decisive fact."""
    def m(fn):
        e, r = copy.deepcopy(ex), copy.deepcopy(rows)
        fn(e, r)
        return e, r
    vendor = db.lookup_vendor_by_uid(ex["issuer"].get("uid"))["vendor"]
    f = set(findings)
    if f == {"ALREADY_PAID"}:
        yield "repair_new_number", "repair", *m(lambda e, r: e.__setitem__("number", (e["number"] or "") + "-B"))
    if vendor and vendor.get("iban") and f <= {"IBAN_DIFFERS_FROM_REGISTERED", "IBAN_CHECK_DIGIT", "IBAN_BELONGS_TO_OTHER_VENDOR"} and f:
        yield "repair_registered_iban", "repair", *m(lambda e, r: e["payment"].__setitem__("iban", vendor["iban"]))
    if f and f <= {"TOTAL_INFLATED", "VAT_NOT_ADDED_UP", "VAT_WRONG_AMOUNT"} and ex.get("subtotal"):
        def fix(e, r):
            rate = 8.1
            r[:] = [VatRow(rate, e["subtotal"], round(e["subtotal"] * rate / 100, 2))]
            e["total"] = round(e["subtotal"] + r[0].amount, 2)
        yield "repair_arithmetic", "repair", *m(fix)
    if f == {"UNKNOWN_VENDOR"}:
        clean = [v for v in db._vendors if not db.check_blacklist(uid=v["uid"], name=v["name"], iban=v["iban"])]
        v = rng.choice(clean)
        def known(e, r):
            e["issuer"]["uid"] = v["uid"]
            if v.get("name"):
                e["issuer"]["name"] = v["name"]
            e["payment"]["iban"] = v["iban"] or e["payment"]["iban"]
        yield "repair_known_vendor", "repair", *m(known)


def generate(train_ids, labels, extractions, db, vat_evidence, per_invoice_cap=6, seed=13):
    """Real cases (gold label) + capped mutations (executed-policy label), then class-balanced.

    Per invoice: up to cap/2 irrelevant changes, and either decisive breaks (pay parents) or
    repairs (not_pay parents), so synthetic data flips in BOTH directions."""
    rng = random.Random(seed)
    real, synth = [], []
    for inv_id in train_ids:
        ex = extractions[inv_id]
        rows = vat_rows_for(inv_id, ex, vat_evidence)
        base = _sample(inv_id, "real", "real", ex, rows, db, gold=labels[inv_id])
        real.append(base)
        ms = list(mutations(ex, rows, db, rng))
        irr = [x for x in ms if x[1] == "irrelevant"]
        dec = [x for x in ms if x[1] == "decisive"] if labels[inv_id] == "pay" else []
        rep = list(repairs(ex, rows, base["findings"], db, rng)) if labels[inv_id] == "not_pay" else []
        rng.shuffle(irr), rng.shuffle(dec)
        half = per_invoice_cap // 2
        for mid, kind, e, r in irr[:half] + dec[:half] + rep:
            synth.append(_sample(inv_id, mid, kind, e, r, db))
    # balance synthetic labels by down-sampling the majority class (no duplication)
    pos = [s for s in synth if s["label"] == "pay"]
    neg = [s for s in synth if s["label"] == "not_pay"]
    rng.shuffle(pos), rng.shuffle(neg)
    k = min(len(pos), len(neg))
    return real + pos[:k] + neg[:k]


def _sample(parent, mid, kind, ex, rows, db, gold=None):
    case = build_case_file(ex, db, rows)
    findings = reference_findings(case)
    policy_label = "not_pay" if findings else "pay"
    return {
        "parent_id": parent, "mutation": mid, "kind": kind,
        "case": case, "label": gold or policy_label, "policy_label": policy_label,
        "findings": findings, "label_source": "gold" if gold else "executed_policy",
    }
