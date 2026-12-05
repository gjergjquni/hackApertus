"""Auditor prompts for the 200 Kaggle test invoices, from the team Reader's structured JSON.

  uv run python scripts/build_test_prompts.py
  -> out/reader_predictions_test.csv   id, extraction (competition fields), vat_rows
  -> data/sft_test/infer.jsonl         one prompt per test invoice (split "test", no label)

Extraction mapping: invoice.eval_structured.to_competition (teammates' code, unchanged).
VAT rows: the structured tax_summary (rate, taxable base, tax amount as printed); when it is empty,
one row from the printed subtotal and VAT total if the rate is a Swiss rate, else
counterfactuals.vat_rows_for (the same derivation the val prompts used).
Prompts are built exactly like build_sft_data.prompt_rec (case file, fixed evidence order).
"""

from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))
from elsinore.casefile import build_case_file  # noqa: E402
from elsinore.settings import SETTINGS  # noqa: E402
from elsinore.counterfactuals import STANDARD_RATES, vat_rows_for  # noqa: E402
from elsinore.evidence import evidence_lines  # noqa: E402
from elsinore.tools import CompanyRecords, VatRow  # noqa: E402
from elsinore.traces import messages  # noqa: E402
from invoice.eval_structured import to_competition  # noqa: E402


def num(v):
    try:
        return float(v) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None


def main() -> int:
    db = CompanyRecords(str(SETTINGS.db_path))
    test_ids = [r["id"] for r in csv.DictReader(open(ROOT / "data/submission.csv", newline="", encoding="utf-8"))]
    out_csv = ROOT / "out/reader_predictions_test.csv"
    out_dir = ROOT / "data/sft_test"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    missing, how = [], {"tax_summary": 0, "printed_vat_total": 0, "derived_like_val": 0, "none": 0}
    with open(out_csv, "w", newline="", encoding="utf-8") as fc, open(out_dir / "infer.jsonl", "w", encoding="utf-8") as fi:
        w = csv.writer(fc)
        w.writerow(["id", "extraction", "vat_rows"])
        for i in test_ids:
            p = ROOT / "structured/test" / f"{i}.json"
            if not p.exists():
                missing.append(i)
                continue
            s = json.loads(p.read_text(encoding="utf-8"))
            ex = to_competition(s)
            rows = [{"rate_percent": num(t.get("tax_rate_percent")), "base": num(t.get("taxable_amount")),
                     "amount": num(t.get("tax_amount"))} for t in (s.get("tax_summary") or [])]
            if not rows:  # no VAT table read: printed VAT total if its rate is a Swiss rate, else as for val
                st, tax = num((s.get("totals") or {}).get("subtotal_excluding_tax")), num((s.get("totals") or {}).get("tax_amount"))
                rate = next((x for x in STANDARD_RATES if st and tax is not None and abs(st * x / 100 - tax) <= 0.02), None)
                if rate is not None:
                    rows, how["printed_vat_total"] = [{"rate_percent": rate, "base": st, "amount": tax}], how["printed_vat_total"] + 1
                else:
                    rows = [{"rate_percent": r.rate_percent, "base": r.base, "amount": r.amount} for r in vat_rows_for(i, ex, {})]
                    how["derived_like_val" if rows else "none"] += 1
            else:
                how["tax_summary"] += 1
            w.writerow([i, json.dumps(ex, ensure_ascii=False), json.dumps(rows)])
            vat = [VatRow(r["rate_percent"], r["base"], r["amount"]) for r in rows]
            case = build_case_file(ex, db, vat)
            rec = {"id": i, "prompt": messages(evidence_lines(case)), "label": None, "case": case, "split": "test"}
            fi.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
    digest = hashlib.sha256((out_dir / "infer.jsonl").read_bytes()).hexdigest()
    print(json.dumps({"test_ids": len(test_ids), "prompts": len(test_ids) - len(missing), "missing": missing,
                      "vat_rows_source": how, "infer_sha256": digest}, indent=1))
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
