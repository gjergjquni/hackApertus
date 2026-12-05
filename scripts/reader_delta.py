"""Apply a Reader rule change to a frozen run, without re-reading the invoices the change does not touch.

  python3 scripts/reader_delta.py --frozen submission.csv --old out/te_v8.csv --new out/te_v10.csv \
      --out out/rd_test_v10.csv

The gateway is not perfectly deterministic: an uncached rerun of the Reader can change a field that has
nothing to do with a rule change (doc-ab2d62019076: a PO number returned as the invoice number). So a new
version is built as the frozen submission plus the rule's effect only:

* --old and --new are the SAME Reader answers (one cache) put through the old and the new rules;
* an invoice is taken from --new only if the rules changed it (old != new) AND the old reading equals the
  frozen extraction, so the change is caused by the rule alone;
* every other invoice keeps the frozen extraction.

The output is a Reader CSV (id, extraction, vat_rows, raw, notes) for make_prompts.py / make_submission.py.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys

csv.field_size_limit(10**9)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--frozen", required=True, help="the frozen submission (id, extraction, disposition)")
    ap.add_argument("--old", required=True, help="Reader CSV of the old rules")
    ap.add_argument("--new", required=True, help="Reader CSV of the new rules, same Reader answers")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    frozen = {r["id"]: json.loads(r["extraction"]) for r in csv.DictReader(open(a.frozen))}
    old = {r["id"]: r for r in csv.DictReader(open(a.old))}
    new = {r["id"]: r for r in csv.DictReader(open(a.new))}
    rows, changed, refused = [], [], []
    for i, ex in frozen.items():
        o, n = old.get(i), new.get(i)
        rule_changed = o and n and o["extraction"] != n["extraction"]
        if rule_changed and json.loads(o["extraction"] or "{}") == ex:
            rows.append(n)
            changed.append(i)
            continue
        if rule_changed:
            refused.append(i)  # the old reading is not the frozen one: the change cannot be attributed
        base = dict(o) if o and json.loads(o["extraction"] or "{}") == ex else {"vat_rows": "[]", "raw": "", "notes": ""}
        base.update(id=i, extraction=json.dumps(ex, ensure_ascii=False))
        rows.append(base)
    with open(a.out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["id", "extraction", "vat_rows", "raw", "notes"], extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    print(json.dumps({"invoices": len(rows), "changed_by_rule": changed, "not_attributable": refused}))
    if refused:
        sys.exit("some rule changes could not be attributed to the rule alone: re-read those invoices")


if __name__ == "__main__":
    main()
