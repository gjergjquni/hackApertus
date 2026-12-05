"""Auditor prompts from a Reader CSV (id, extraction, vat_rows), for any split.

  python3 scripts/make_prompts.py --reader out/rd_test.csv --split test --out data/sft_rd/infer_test.jsonl
  python3 scripts/make_prompts.py --reader out/rd_val.csv --split val --labels --out data/sft_rd/val.jsonl

The case file is built by code from the Reader's extraction and VAT rows plus read-only lookups
(vendor master, blacklist, payment history); evidence order is fixed at inference, exactly like
build_sft_data.prompt_rec. With --labels, the gold disposition (train.csv) is attached for scoring.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from elsinore.casefile import build_case_file  # noqa: E402
from elsinore.settings import SETTINGS  # noqa: E402
from elsinore.evidence import evidence_lines  # noqa: E402
from elsinore.tools import CompanyRecords, VatRow  # noqa: E402
from elsinore.traces import messages  # noqa: E402

csv.field_size_limit(10**9)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reader", required=True)
    ap.add_argument("--split", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--labels", action="store_true")
    a = ap.parse_args()
    db = CompanyRecords(str(SETTINGS.db_path))
    gold = {r["id"]: r["disposition"] for r in csv.DictReader(open(ROOT / "data/train.csv", encoding="utf-8"))} if a.labels else {}
    out = ROOT / a.out
    out.parent.mkdir(parents=True, exist_ok=True)
    n = empty = 0
    with open(out, "w", encoding="utf-8") as f:
        for r in csv.DictReader(open(ROOT / a.reader, encoding="utf-8")):
            ex = json.loads(r["extraction"]) if r["extraction"] else {}
            if not ex:
                empty += 1
            vat = [VatRow(v.get("rate_percent"), v.get("base"), v.get("amount"))
                   for v in json.loads(r.get("vat_rows") or "[]")]
            case = build_case_file(ex, db, vat)
            rec = {"id": r["id"], "prompt": messages(evidence_lines(case)), "label": gold.get(r["id"]),
                   "case": case, "split": a.split}
            f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
            n += 1
    print(json.dumps({"prompts": n, "empty_extractions": empty,
                      "sha256": hashlib.sha256(out.read_bytes()).hexdigest()}))


if __name__ == "__main__":
    main()
