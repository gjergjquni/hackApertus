"""Build the Auditor fine-tuning data. Runs on a laptop (no GPU).

  uv run python scripts/build_sft_data.py --teacher            # 70B teacher traces via the gateway
  uv run python scripts/build_sft_data.py                       # offline: oracle targets (say so in the report)
  uv run python scripts/build_sft_data.py --pred-csv out/reader_predictions.csv --teacher

--pred-csv: the Reader's output for train AND test, columns id,extraction[,vat_rows]
(vat_rows = JSON list of {"rate_percent","base","amount"}). With it, training case files use
PREDICTED extractions (realistic OCR noise); without it, gold extractions (val/test then need it later).

Writes data/sft/{train,val,infer}.jsonl, manifest.json, audit.json. Never writes a 'final' invoice.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from elsinore.auditor import answer_schema  # noqa: E402
from elsinore.casefile import build_case_file  # noqa: E402
from elsinore.counterfactuals import _sample, generate, load_vat_evidence, vat_rows_for  # noqa: E402
from elsinore.evidence import evidence_lines  # noqa: E402
from elsinore.tools import CompanyRecords, VatRow  # noqa: E402
from elsinore.traces import messages, oracle_answer, sft_record, verify  # noqa: E402

TEACHER = "apertus-v1-5-70b"


def read_ids(path):
    return [x for x in Path(path).read_text(encoding="utf-8").split() if x]


def load_pred(path):
    ex, vat = {}, {}
    if not path:
        return ex, vat
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            try:
                ex[r["id"]] = json.loads(r["extraction"])
            except (json.JSONDecodeError, TypeError):
                continue
            if r.get("vat_rows"):
                vat[r["id"]] = [VatRow(v.get("rate_percent"), v.get("base"), v.get("amount")) for v in json.loads(r["vat_rows"])]
    return ex, vat


def teacher_answer(sample, lines):
    """First attempt without the label; one retry with the verifier's errors, still without the label."""
    from elsinore.gateway import GatewayError, chat, content
    msgs = messages(lines)
    errs = ["no answer"]
    for attempt in range(2):
        try:
            raw = content(chat(TEACHER, msgs, schema=answer_schema()))
            ans = json.loads(raw)
        except (GatewayError, json.JSONDecodeError, KeyError) as e:
            ans, errs = None, [f"call/parse failed: {e}"]
            continue
        errs = verify(ans, sample, lines)
        if not errs:
            return ans, attempt, []
        msgs = msgs + [{"role": "assistant", "content": raw},
                       {"role": "user", "content": "A software check found these problems in your answer:\n- "
                        + "\n- ".join(errs) + "\nRe-read the evidence and answer again in the same JSON format."}]
    return None, 2, errs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    ap.add_argument("--pred-csv", default=None)
    ap.add_argument("--teacher", action="store_true")
    ap.add_argument("--fill-oracle", action="store_true", help="use oracle targets for quarantined samples (reported)")
    ap.add_argument("--cap", type=int, default=6, help="max variations per real invoice")
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()
    root = Path(a.root)
    out = root / "data/sft"
    out.mkdir(parents=True, exist_ok=True)

    db = CompanyRecords(str(root / "data/elsinore.sqlite"))
    rows = {r["id"]: r for r in csv.DictReader(open(root / "data/train.csv", newline="", encoding="utf-8"))}
    gold = {i: json.loads(r["extraction"]) for i, r in rows.items()}
    labels = {i: r["disposition"] for i, r in rows.items()}
    ve = load_vat_evidence(str(root / "research/rules/arith_evidence.csv"))
    pred, pred_vat = load_pred(a.pred_csv)
    dev, val = read_ids(root / "splits/dev.txt"), read_ids(root / "splits/val.txt")
    final = set(read_ids(root / "splits/final.txt"))
    assert not (set(dev) | set(val)) & final, "final invoices leaked into dev/val"

    extraction = {i: pred.get(i, gold[i]) for i in rows}
    source = "predicted" if pred else "gold"

    # ---- training samples (dev only)
    samples = generate(dev, labels, {i: extraction[i] for i in dev}, db, ve, per_invoice_cap=a.cap)
    lines_all = [evidence_lines(s["case"], seed=n) for n, s in enumerate(samples)]

    stats = Counter()
    if a.teacher:
        with ThreadPoolExecutor(a.workers) as pool:
            results = list(pool.map(lambda t: teacher_answer(*t), zip(samples, lines_all)))
    else:
        results = [(oracle_answer(s, l), 0, []) for s, l in zip(samples, lines_all)]

    quarantine = []
    with open(out / "train.jsonl", "w", encoding="utf-8") as f:
        for n, (s, l, (ans, attempts, errs)) in enumerate(zip(samples, lines_all, results)):
            target = "teacher" if a.teacher else "oracle"
            if ans is None:
                quarantine.append({"parent_id": s["parent_id"], "mutation": s["mutation"], "label": s["label"], "errors": errs})
                stats[f"quarantined_{s['label']}_{s['kind']}"] += 1
                if not a.fill_oracle:
                    continue
                ans, target = oracle_answer(s, l), "oracle_fill"
            stats[f"kept_{target}_attempt{attempts}"] += 1
            rec = sft_record(s, ans, seed=n)
            rec["meta"]["target"] = target
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    # ---- validation (real val invoices, gold labels, for checkpoint choice) and inference prompts
    def prompt_rec(inv_id, ex, vat, label=None):
        case = build_case_file(ex, db, vat)
        lines = evidence_lines(case)  # fixed order at inference
        return {"id": inv_id, "prompt": messages(lines), "label": label,
                "case": case}

    with open(out / "val.jsonl", "w", encoding="utf-8") as f:
        for i in val:
            vat = pred_vat.get(i) or vat_rows_for(i, extraction[i], ve)
            f.write(json.dumps(prompt_rec(i, extraction[i], vat, labels[i]), ensure_ascii=False, default=str) + "\n")

    test_ids = [r["id"] for r in csv.DictReader(open(root / "data/submission.csv", newline="", encoding="utf-8"))]
    n_test = 0
    with open(out / "infer.jsonl", "w", encoding="utf-8") as f:
        for i in val:
            vat = pred_vat.get(i) or vat_rows_for(i, extraction[i], ve)
            f.write(json.dumps({**prompt_rec(i, extraction[i], vat), "split": "val"}, ensure_ascii=False, default=str) + "\n")
        for i in test_ids:
            if i in pred:
                f.write(json.dumps({**prompt_rec(i, pred[i], pred_vat.get(i, [])), "split": "test"}, ensure_ascii=False, default=str) + "\n")
                n_test += 1

    (out / "quarantine.json").write_text(json.dumps(quarantine, indent=1), encoding="utf-8")
    kept = sum(v for k, v in stats.items() if k.startswith("kept"))
    audit = {
        "extraction_source": source, "teacher": TEACHER if a.teacher else "none (oracle targets)",
        "train_records": kept, "real_dev_invoices": len(dev),
        "train_label_counts": dict(Counter(json.loads(json.loads(l)["completion"][0]["content"])["z1_decision"]
                                           for l in open(out / "train.jsonl", encoding="utf-8"))),
        "teacher_stats": dict(stats), "quarantined": len(quarantine),
        "val_invoices": len(val), "test_prompts": n_test,
        "final_invoices_written": 0,
        "sha256": {p: hashlib.sha256((out / p).read_bytes()).hexdigest() for p in ("train.jsonl", "val.jsonl", "infer.jsonl")},
    }
    (out / "audit.json").write_text(json.dumps(audit, indent=1), encoding="utf-8")
    print(json.dumps(audit, indent=1))
    if n_test == 0:
        print("NOTE: no --pred-csv with test predictions, so infer.jsonl holds val only. "
              "Run the Reader on data/test and pass --pred-csv to add the 200 test prompts.")


if __name__ == "__main__":
    main()
