# /// script
# requires-python = ">=3.10"
# dependencies = [
#   "torch>=2.6",
#   "transformers>=4.56,<5",
#   "peft>=0.17",
#   "accelerate>=1.0",
#   "huggingface_hub>=0.34",
#   "safetensors",
# ]
# ///
"""Inference only, on HF Jobs: base + the pushed LoRA adapter -> predictions for new prompts.

Used for the 200 Kaggle test prompts after run A (ft_job.py has no inference-only mode).
Generation, rendering and parsing are copied from ft_job.py unchanged (greedy, left padding,
eos=<|assistant_end|>, our own system message). Before the new prompts, the 80 val prompts are
re-scored as a reload check: the balanced accuracy must match run A's best epoch.

  hf jobs run --flavor h200 --timeout 30m -s HF_TOKEN -v hf://datasets/ORG/elsinore-sft:/repo \
    ghcr.io/astral-sh/uv:python3.12-bookworm uv run /repo/scripts/infer_job.py \
    --val /repo/sft/val.jsonl --infer /repo/sft_test/infer.jsonl --revision <base sha> \
    --adapter ORG/apertus-v1.5-8b-elsinore-auditor --adapter-revision <sha> \
    --hub-preds ORG/elsinore-auditor-preds --out-name predictions_test.jsonl
"""

import argparse
import json
import os
import re
import sys
import time

import torch

p = argparse.ArgumentParser()
p.add_argument("--base", default="andreasmartin/apertus-v1.5-8b-text")
p.add_argument("--revision", required=True)
p.add_argument("--adapter", required=True)
p.add_argument("--adapter-revision", required=True)
p.add_argument("--val", required=True)
p.add_argument("--infer", required=True)
p.add_argument("--hub-preds", required=True)
p.add_argument("--out-name", default="predictions_test.jsonl")
p.add_argument("--gen-batch", type=int, default=8)
p.add_argument("--max-new", type=int, default=900)
a = p.parse_args()
T0 = time.time()


def log(msg, **kw):
    print(json.dumps({"t_min": round((time.time() - T0) / 60, 2), "msg": msg, **kw}, ensure_ascii=False), flush=True)


if not torch.cuda.is_available():
    sys.exit("NO-GO: no CUDA GPU. This script must run on HF Jobs.")
assert os.environ.get("HF_TOKEN"), "NO-GO: pass -s HF_TOKEN"
log("gpu", name=torch.cuda.get_device_name(0))

import transformers  # noqa: E402
from huggingface_hub import HfApi  # noqa: E402
from peft import PeftModel  # noqa: E402
from transformers import AutoModelForCausalLM, AutoTokenizer  # noqa: E402

transformers.set_seed(42)
log("versions", torch=torch.__version__, transformers=transformers.__version__)


def read(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


val_rows, infer_rows = read(a.val), read(a.infer)
log("data", val=len(val_rows), infer=len(infer_rows))

tok = AutoTokenizer.from_pretrained(a.base, revision=a.revision)
END = tok.convert_tokens_to_ids("<|assistant_end|>")
assert END is not None and END != tok.unk_token_id
PAD = tok.pad_token_id if tok.pad_token_id not in (None, END) else None
if PAD is None:
    PAD = tok.convert_tokens_to_ids("<pad>") if "<pad>" in tok.get_vocab() else 3
assert PAD != END
log("tokens", end=END, pad=PAD)


def render_prompt(msgs):
    text = tok.apply_chat_template(msgs, add_generation_prompt=True, tokenize=False)
    assert "Omni" not in text, "default system prompt leaked in: always pass our own system message"
    return text


model = AutoModelForCausalLM.from_pretrained(a.base, revision=a.revision, dtype=torch.bfloat16,
                                             attn_implementation="sdpa").to("cuda")
model = PeftModel.from_pretrained(model, a.adapter, revision=a.adapter_revision).to("cuda")
model.eval()
model.config.use_cache = True
log("adapter_loaded", adapter=a.adapter, revision=a.adapter_revision)


def parse(text):
    text = re.sub(r"<\|inner_prefix\|>.*?<\|inner_suffix\|>", "", text, flags=re.S)
    m = re.search(r"\{.*\}", text, flags=re.S)
    if not m:
        return None
    try:
        obj = json.loads(m.group(0))
    except json.JSONDecodeError:
        return None
    return obj if obj.get("z1_decision") in ("pay", "not_pay") else None


@torch.inference_mode()
def generate(rows):
    tok.padding_side = "left"
    outs = []
    for i in range(0, len(rows), a.gen_batch):
        chunk = rows[i:i + a.gen_batch]
        texts = [render_prompt(r["prompt"]) for r in chunk]
        batch = tok(texts, add_special_tokens=False, return_tensors="pt", padding=True).to("cuda")
        gen = model.generate(**batch, do_sample=False, max_new_tokens=a.max_new, eos_token_id=END, pad_token_id=PAD)
        for r, g in zip(chunk, gen[:, batch["input_ids"].shape[1]:]):
            raw = tok.decode(g, skip_special_tokens=True)
            outs.append({"id": r.get("id"), "split": r.get("split"), "raw": raw, "answer": parse(raw)})
    return outs


def score(outs, rows):
    gold = [r["label"] for r in rows]
    pred = [(o["answer"] or {}).get("z1_decision", "invalid") for o in outs]
    rec = {}
    for c in ("pay", "not_pay"):
        idx = [i for i, g in enumerate(gold) if g == c]
        rec[c] = sum(pred[i] == c for i in idx) / max(1, len(idx))
    return {"balanced_accuracy": round((rec["pay"] + rec["not_pay"]) / 2, 4),
            "false_payments": sum(g == "not_pay" and p == "pay" for g, p in zip(gold, pred)),
            "false_holds": sum(g == "pay" and p == "not_pay" for g, p in zip(gold, pred)),
            "invalid_outputs": pred.count("invalid"), "n": len(gold)}


reload_check = score(generate(val_rows), val_rows)
log("reload_check_val", **reload_check)

preds = generate(infer_rows)
with open(f"/tmp/{a.out_name}", "w", encoding="utf-8") as f:
    for o in preds:
        f.write(json.dumps(o, ensure_ascii=False) + "\n")
meta = {"args": vars(a), "reload_check_val": reload_check, "minutes": round((time.time() - T0) / 60, 1),
        "valid_outputs": sum(o["answer"] is not None for o in preds), "n": len(preds)}
with open("/tmp/infer_metrics.json", "w", encoding="utf-8") as f:
    json.dump(meta, f, indent=1)
api = HfApi()
api.upload_file(path_or_fileobj=f"/tmp/{a.out_name}", path_in_repo=a.out_name, repo_id=a.hub_preds, repo_type="dataset")
api.upload_file(path_or_fileobj="/tmp/infer_metrics.json", path_in_repo=a.out_name.replace(".jsonl", "_metrics.json"),
                repo_id=a.hub_preds, repo_type="dataset")
log("DONE", minutes=meta["minutes"], valid_outputs=meta["valid_outputs"], n=meta["n"])
