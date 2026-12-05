"""Run a prompted Apertus model (no fine-tune) as the Auditor over data/sft/infer.jsonl.

  uv run python scripts/prompted_auditor.py --model apertus-v1-5-70b   # baseline R4b and fallback
  uv run python scripts/prompted_auditor.py --model apertus-v1-5-8b    # baseline R4

Writes out/predictions_<model>.jsonl in the same format as the fine-tuning job.
"""

from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from elsinore.auditor import answer_schema  # noqa: E402
from elsinore.gateway import GatewayError, chat, content  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--model", default="apertus-v1-5-70b")
ap.add_argument("--infer", default="data/sft/infer.jsonl")
ap.add_argument("--split", default=None, help="val or test; default both")
ap.add_argument("--workers", type=int, default=8)
a = ap.parse_args()

rows = [json.loads(l) for l in open(a.infer, encoding="utf-8") if l.strip()]
rows = [r for r in rows if a.split in (None, r.get("split"))]


def run(r):
    try:
        raw = content(chat(a.model, r["prompt"], schema=answer_schema()))
        ans = json.loads(raw)
        ans = ans if ans.get("z1_decision") in ("pay", "not_pay") else None
    except (GatewayError, json.JSONDecodeError, KeyError) as e:
        raw, ans = f"ERROR {e}", None
    return {"id": r["id"], "split": r.get("split"), "raw": raw, "answer": ans}


with ThreadPoolExecutor(a.workers) as pool:
    preds = list(pool.map(run, rows))
Path("out").mkdir(exist_ok=True)
out = Path(f"out/predictions_{a.model}.jsonl")
out.write_text("".join(json.dumps(p, ensure_ascii=False) + "\n" for p in preds), encoding="utf-8")
print(f"{out}: {sum(p['answer'] is not None for p in preds)}/{len(preds)} valid")
