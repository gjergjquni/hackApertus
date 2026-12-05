"""Auditor on-prem: case-file prompts -> predictions, in the format of scripts/infer_job.py.

  # production: the fine-tuned Apertus-8B Auditor (base + LoRA) behind any OpenAI-compatible server
  # on the premises, e.g. vLLM (see .env.example for the exact serve command)
  python3 scripts/local_auditor.py --backend apertus --infer data/sft_rd/infer_test.jsonl \
      --out out/preds_rd/preds_test.jsonl

  # fallback without a GPU: the executed rulebook (reference_policy). NOT an Apertus answer:
  # every row is marked backend=rulebook and apply_auditor.py records source=rulebook in the trail.
  python3 scripts/local_auditor.py --backend rulebook --infer data/sft_rd/infer_test.jsonl \
      --out out/preds_rd/preds_test.jsonl

Environment for --backend apertus:
  AUDITOR_BASE_URL  OpenAI-compatible endpoint serving the adapter (default: LLM_BASE_URL)
  AUDITOR_MODEL     served model name of the adapter (default: elsinore-auditor)
  AUDITOR_API_KEY   key, if the server needs one (default: LLM_API_KEY)
  AUDITOR_STOP_TOKEN_IDS  e.g. 68 (<|assistant_end|>, the eos infer_job.py generates with; vLLM extension)
Greedy decoding (temperature 0, seed 0), max 900 new tokens, answers cached on disk
(ELSINORE_LLM_CACHE, default cache/auditor), parsed exactly like infer_job.parse.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
os.environ.setdefault("ELSINORE_LLM_CACHE", str(ROOT / "cache/auditor"))
from elsinore.gateway import GatewayError, chat, content  # noqa: E402
from elsinore.reference_policy import reference_findings  # noqa: E402


def parse(text: str | None) -> dict | None:
    """Same as scripts/infer_job.py: drop the reasoning span, take the JSON object, require a decision."""
    text = re.sub(r"<\|inner_prefix\|>.*?<\|inner_suffix\|>", "", text or "", flags=re.S)
    m = re.search(r"\{.*\}", text, flags=re.S)
    if not m:
        return None
    try:
        obj = json.loads(m.group(0))
    except json.JSONDecodeError:
        return None
    return obj if isinstance(obj, dict) and obj.get("z1_decision") in ("pay", "not_pay") else None


def rulebook(row: dict) -> dict:
    findings = reference_findings(row["case"])
    answer = {"z1_decision": "not_pay" if findings else "pay",
              "z2_reason_for_clerk": "rulebook fallback: " + (", ".join(findings) or "all payment controls pass")}
    return {"id": row["id"], "split": row.get("split"), "raw": None, "answer": answer, "backend": "rulebook"}


def apertus(row: dict, model: str, base_url: str | None, api_key: str | None, extra: dict) -> dict:
    try:
        raw = content(chat(model, row["prompt"], max_tokens=900, timeout=300, base_url=base_url, api_key=api_key,
                           extra=extra))
    except GatewayError as e:
        raw = f"ERROR {e}"
    return {"id": row["id"], "split": row.get("split"), "raw": raw, "answer": parse(raw), "backend": "apertus"}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--backend", choices=["apertus", "rulebook"], required=True)
    ap.add_argument("--infer", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    rows = [json.loads(line) for line in open(a.infer, encoding="utf-8") if line.strip()]
    if a.backend == "rulebook":
        preds = [rulebook(r) for r in rows]
    else:
        base_url = os.environ.get("AUDITOR_BASE_URL") or os.environ.get("LLM_BASE_URL")
        if not base_url:
            sys.exit("set AUDITOR_BASE_URL (on-prem server with the Auditor adapter) or run with AUDITOR=rulebook")
        model = os.environ.get("AUDITOR_MODEL", "elsinore-auditor")
        key = os.environ.get("AUDITOR_API_KEY") or os.environ.get("LLM_API_KEY")
        stop = [int(x) for x in os.environ.get("AUDITOR_STOP_TOKEN_IDS", "").split(",") if x.strip()]
        extra = {"stop_token_ids": stop} if stop else {}
        with ThreadPoolExecutor(a.workers) as pool:  # map keeps the input order
            preds = list(pool.map(lambda r: apertus(r, model, base_url, key, extra), rows))
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(json.dumps(p, ensure_ascii=False) + "\n" for p in preds), encoding="utf-8")
    valid = sum(p["answer"] is not None for p in preds)
    print(json.dumps({"backend": a.backend, "n": len(preds), "valid": valid, "out": str(out)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
