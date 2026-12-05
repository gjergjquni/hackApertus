"""Turn Auditor predictions into decisions: citation check, block-only veto, fallback, metrics.

  # score any variant on the 80 validation invoices
  uv run python scripts/apply_auditor.py --preds out/predictions.jsonl --report-val
  # write the Kaggle file: the Reader's extraction + the Auditor's disposition
  uv run python scripts/apply_auditor.py --preds out/predictions.jsonl \
      --fallback-preds out/predictions_apertus-v1-5-70b.jsonl \
      --reader-csv out/reader_submission.csv --out submission.csv

Decision per invoice:
1. the Auditor's z1_decision (fine-tuned 8B, or whichever --preds you pass);
2. if its output is invalid, the fallback Apertus prediction (prompted 70B);
3. the guardrail: a 'pay' becomes 'not_pay' on any payment control that code can verify (missing
   mandatory field, check digit, vendor master, blacklist, payment history, arithmetic; see
   reference_policy.CONTROL_VETO). Code never turns not_pay into pay.
Every step is written to out/audit_trail.jsonl; veto and fallback rates are printed (report them).
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from elsinore.auditor import CHECKS, final_decision  # noqa: E402
from elsinore.reference_policy import reference_findings  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--preds", required=True)
ap.add_argument("--fallback-preds", default=None)
ap.add_argument("--infer", default="data/sft/infer.jsonl")
ap.add_argument("--val", default="data/sft/val.jsonl", help="labelled val prompts; optional (only for --report-val)")
ap.add_argument("--reader-csv", default=None, help="id,extraction,disposition from the team pipeline")
ap.add_argument("--out", default=None)
ap.add_argument("--trail-out", default="out/audit_trail.jsonl")
ap.add_argument("--report-val", action="store_true")
a = ap.parse_args()


def load(path):
    return {r["id"]: r for r in map(json.loads, open(path, encoding="utf-8")) if r} if path else {}


preds, fallback, infer = load(a.preds), load(a.fallback_preds), load(a.infer)
labels = {r["id"]: r["label"] for r in map(json.loads, open(a.val, encoding="utf-8"))} if Path(a.val).exists() else {}
if a.report_val and not labels:
    sys.exit(f"--report-val needs the labelled val prompts: {a.val} not found")

trail, stats = [], Counter()
for inv_id, row in infer.items():
    case = row["case"]
    n_lines = len(re.findall(r"^E\d+ \|", row["prompt"][1]["content"], flags=re.M))
    ans = (preds.get(inv_id) or {}).get("answer")
    # "auditor" = the fine-tuned Apertus Auditor; "rulebook" = the explicit no-GPU fallback (not Apertus)
    source = "rulebook" if (preds.get(inv_id) or {}).get("backend") == "rulebook" else "auditor"
    if ans is not None:
        cited = {int(x) for k in CHECKS for x in re.findall(r"E(\d+)", str((ans.get(k) or {}).get("a_evidence", "")))}
        if any(c < 1 or c > n_lines for c in cited):
            stats["invalid_citation"] += 1
            ans = None
    if ans is None and fallback.get(inv_id, {}).get("answer"):
        ans, source = fallback[inv_id]["answer"], "fallback_70b"
    if ans is None:  # no valid Apertus answer at all: fail safe, never pay unchecked
        decision, veto, source = "not_pay", ["NO_VALID_MODEL_OUTPUT"], "fail_safe"
    else:
        decision, veto = final_decision(ans["z1_decision"], case)
    stats[source] += 1
    stats["vetoed"] += bool(veto) and source != "fail_safe"
    trail.append({"id": inv_id, "split": row.get("split"), "source": source,
                  "model_decision": (ans or {}).get("z1_decision"), "final": decision, "veto": veto,
                  "reference_findings": reference_findings(case),
                  "reason": (ans or {}).get("z2_reason_for_clerk")})

Path(a.trail_out).parent.mkdir(parents=True, exist_ok=True)
Path(a.trail_out).write_text("".join(json.dumps(t, ensure_ascii=False) + "\n" for t in trail), encoding="utf-8")
print("sources and vetoes:", dict(stats))

if a.report_val:
    val = [t for t in trail if t["id"] in labels]
    for key in ("model_decision", "final"):
        rec = {}
        for c in ("pay", "not_pay"):
            idx = [t for t in val if labels[t["id"]] == c]
            rec[c] = sum(t[key] == c for t in idx) / max(1, len(idx))
        fp = sum(labels[t["id"]] == "not_pay" and t[key] == "pay" for t in val)
        fh = sum(labels[t["id"]] == "pay" and t[key] == "not_pay" for t in val)
        print(f"{key:15s} n={len(val)} BA={(rec['pay'] + rec['not_pay']) / 2:.4f} "
              f"pay_recall={rec['pay']:.3f} not_pay_recall={rec['not_pay']:.3f} false_payments={fp} false_holds={fh}")
    agree = sum(t["model_decision"] == ("not_pay" if t["reference_findings"] else "pay") for t in val)
    print(f"agreement with executed rulebook on val: {agree}/{len(val)}")

if a.out and a.reader_csv:
    final = {t["id"]: t["final"] for t in trail if t.get("split") == "test"}
    with open(a.reader_csv, newline="", encoding="utf-8") as f, open(a.out, "w", newline="", encoding="utf-8") as g:
        r, w = csv.DictReader(f), None
        missing = 0
        for row in r:
            w = w or csv.DictWriter(g, fieldnames=["id", "extraction", "disposition"])
            if w and g.tell() == 0:
                w.writeheader()
            if row["id"] in final:
                row["disposition"] = final[row["id"]]
            else:
                missing += 1
            w.writerow({k: row[k] for k in ("id", "extraction", "disposition")})
    print(f"wrote {a.out}; {missing} rows kept the pipeline's own disposition (no Auditor output)")
