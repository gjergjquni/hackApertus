"""Score an extraction CSV (id, extraction[, disposition]) against data/train.csv with the official Scorer.

  python3 scripts/score_extraction.py out/vx_train.csv [--show-errors 20]

Prints the weighted extraction score, each field's accuracy (address parts split out), and,
if the CSV has a disposition column, the balanced accuracy and the leaderboard product.
Only the invoices present in the CSV are scored.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from utils.constants import ExtractionScoringField  # noqa: E402
from utils.metric import Scorer  # noqa: E402
from utils.models import InvoiceExtraction  # noqa: E402

csv.field_size_limit(10**9)


def load_ex(s):
    if not s:
        return None
    try:
        return InvoiceExtraction.model_validate(json.loads(s))
    except Exception:  # noqa: BLE001
        d = json.loads(s)
        sys.path.insert(0, str(ROOT / "src"))
        from invoice.submission import to_extraction
        return to_extraction(d)[0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pred")
    ap.add_argument("--show-errors", type=int, default=0)
    ap.add_argument("--field", default=None, help="only show errors of this field")
    a = ap.parse_args()
    gold = {r["id"]: r for r in csv.DictReader(open(ROOT / "data/train.csv", encoding="utf-8"))}
    pred = list(csv.DictReader(open(a.pred, encoding="utf-8")))
    per_field, parts, ws, errs = defaultdict(list), defaultdict(list), [], []
    dec = []
    for r in pred:
        g = InvoiceExtraction.model_validate(json.loads(gold[r["id"]]["extraction"]))
        p = load_ex(r.get("extraction"))
        sc = Scorer.score_extraction(g, p)
        ws.append(sc.weighted_mean)
        for f, v in sc.field_scores.items():
            per_field[f.value].append(v)
            if v < 1:
                errs.append((r["id"], f.value, Scorer._read_field(g, f), Scorer._read_field(p, f) if p else None))
        if p:
            for k in ("street", "house_number", "zip", "city", "country"):
                parts[k].append(getattr(g.issuer.address, k) == getattr(p.issuer.address, k))
        if r.get("disposition"):
            dec.append((gold[r["id"]]["disposition"], r["disposition"]))
    ext = sum(ws) / len(ws)
    print(f"n={len(ws)} extraction={ext:.4f}")
    for f in ExtractionScoringField:
        v = per_field[f.value]
        print(f"  {f.value:18s} {sum(v) / len(v):.3f}")
    for k, v in parts.items():
        print(f"    address.{k:12s} {sum(v) / len(v):.3f}")
    if dec:
        rec = {c: sum(p == c for g, p in dec if g == c) / max(1, sum(g == c for g, _ in dec)) for c in ("pay", "not_pay")}
        ba = (rec["pay"] + rec["not_pay"]) / 2
        print(f"balanced_accuracy={ba:.4f} (pay {rec['pay']:.3f} not_pay {rec['not_pay']:.3f})  product={ext * ba:.4f}")
    shown = [e for e in errs if not a.field or e[1] == a.field][: a.show_errors]
    for e in shown:
        print("ERR", e[0], e[1], "| gold:", e[2], "| pred:", e[3])


if __name__ == "__main__":
    main()
