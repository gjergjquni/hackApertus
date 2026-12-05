"""submission.csv from the Reader's extractions and the Auditor's final decisions.

  python3 scripts/make_submission.py --reader out/rd_test.csv --trail out/audit_trail_test.jsonl --out submission.csv

Every extraction goes through the organisers' InvoiceExtraction model (invoice.submission.write_submission)
and the file is read back with the organisers' reader (check_submission). An invoice without an
Auditor decision is refused (not_pay): the system never pays by default.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))
from invoice.submission import check_submission, write_submission  # noqa: E402

csv.field_size_limit(10**9)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reader", required=True)
    ap.add_argument("--trail", required=True)
    ap.add_argument("--out", default="submission.csv")
    ap.add_argument("--ids", default="data/submission.csv",
                    help="CSV whose id column lists the test invoices, in order (Kaggle's sample submission)")
    a = ap.parse_args()
    final = {t["id"]: t["final"] for t in map(json.loads, open(ROOT / a.trail, encoding="utf-8"))}
    test_ids = [r["id"] for r in csv.DictReader(open(ROOT / a.ids, encoding="utf-8"))]
    reader = {r["id"]: r for r in csv.DictReader(open(ROOT / a.reader, encoding="utf-8"))}
    rows, no_decision, no_extraction = [], 0, 0
    for i in test_ids:
        ex = json.loads(reader[i]["extraction"]) if i in reader and reader[i]["extraction"] else {}
        no_extraction += not ex
        d = final.get(i)
        no_decision += d is None
        rows.append((i, ex, d or "not_pay"))
    dropped = write_submission(rows, ROOT / a.out)
    problems = check_submission(ROOT / a.out, template=ROOT / a.ids)
    print(json.dumps({"rows": len(rows), "dispositions": Counter(r[2] for r in rows), "no_decision": no_decision,
                      "no_extraction": no_extraction, "invoices_with_dropped_values": len(dropped),
                      "problems": problems[:10]}, default=str))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
