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
"""LoRA fine-tune of the Apertus 8B Auditor on Hugging Face Jobs, then batch inference.

Smoke run (~$0.50, ~15 min):
  hf jobs uv run --flavor l40sx1 --timeout 45m -s HF_TOKEN -v ./data/sft:/data \
     scripts/ft_job.py --smoke --hub-adapter TEAM/elsinore-auditor-smoke --hub-preds TEAM/elsinore-auditor-preds

Full run (~$3-5):
  hf jobs uv run --flavor h200 --timeout 3h -s HF_TOKEN -v ./data/sft:/data \
     scripts/ft_job.py --hub-adapter TEAM/apertus-v1.5-8b-elsinore-auditor --hub-preds TEAM/elsinore-auditor-preds
  (fallback flavor: a100-large)

Inputs in /data: train.jsonl (prompt/completion), val.jsonl (prompt + gold label), infer.jsonl (val + test prompts).
Outputs (pushed, because the job disk is wiped): best adapter -> --hub-adapter (private),
predictions.jsonl + metrics.json -> --hub-preds (private dataset).
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import time

import torch

p = argparse.ArgumentParser()
p.add_argument("--base", default="andreasmartin/apertus-v1.5-8b-text")
p.add_argument("--revision", default="main", help="PIN a commit hash for the real run")
p.add_argument("--data", default="/data")
p.add_argument("--hub-adapter", required=True)
p.add_argument("--hub-preds", required=True)
p.add_argument("--epochs", type=float, default=2)
p.add_argument("--lr", type=float, default=2e-4)
p.add_argument("--rank", type=int, default=16)
p.add_argument("--max-len", type=int, default=3072)
p.add_argument("--batch", type=int, default=4)
p.add_argument("--accum", type=int, default=4)
p.add_argument("--gen-batch", type=int, default=8)
p.add_argument("--max-new", type=int, default=900)
p.add_argument("--seed", type=int, default=42)
p.add_argument("--smoke", action="store_true")
p.add_argument("--skip-base-eval", action="store_true")
a = p.parse_args()

T0 = time.time()
LOG = {"args": vars(a), "events": []}


def log(msg, **kw):
    line = {"t_min": round((time.time() - T0) / 60, 2), "msg": msg, **kw}
    LOG["events"].append(line)
    print(json.dumps(line, ensure_ascii=False), flush=True)


# ---------------------------------------------------------------- Gate A: environment
if not torch.cuda.is_available():
    sys.exit("NO-GO: no CUDA GPU. This script must run on HF Jobs, never on a laptop.")
assert torch.cuda.is_bf16_supported(), "NO-GO: GPU without bf16"
free, total = torch.cuda.mem_get_info()
log("gpu", name=torch.cuda.get_device_name(0), total_gb=round(total / 2**30, 1), free_gb=round(free / 2**30, 1))
assert os.environ.get("HF_TOKEN"), "NO-GO: pass -s HF_TOKEN"

import transformers  # noqa: E402
from huggingface_hub import HfApi, create_repo  # noqa: E402
from peft import LoraConfig, get_peft_model, get_peft_model_state_dict, set_peft_model_state_dict  # noqa: E402
from transformers import AutoModelForCausalLM, AutoTokenizer, Trainer, TrainerCallback, TrainingArguments  # noqa: E402

transformers.set_seed(a.seed)
log("versions", torch=torch.__version__, transformers=transformers.__version__)


def read(name, limit=None):
    with open(os.path.join(a.data, name), encoding="utf-8") as f:
        rows = [json.loads(l) for l in f if l.strip()]
    return rows[:limit] if limit else rows


train_rows = read("train.jsonl", 32 if a.smoke else None)
val_rows = read("val.jsonl", 8 if a.smoke else None)
infer_rows = read("infer.jsonl", 8 if a.smoke else None)
log("data", train=len(train_rows), val=len(val_rows), infer=len(infer_rows))

# ---------------------------------------------------------------- Gate B: tokenizer and chat template
tok = AutoTokenizer.from_pretrained(a.base, revision=a.revision)
END_TOKEN = "<|assistant_end|>"
END = tok.convert_tokens_to_ids(END_TOKEN)
assert END is not None and END != tok.unk_token_id, "NO-GO: <|assistant_end|> not in vocabulary"
PAD = tok.pad_token_id if tok.pad_token_id not in (None, END) else None
if PAD is None:  # never pad with the end token: masking pads would also mask the real end of turn
    PAD = tok.convert_tokens_to_ids("<pad>") if "<pad>" in tok.get_vocab() else 3
assert PAD != END
log("tokens", end=END, pad=PAD, bos=tok.bos_token_id, vocab=len(tok))


def render_prompt(msgs):
    text = tok.apply_chat_template(msgs, add_generation_prompt=True, tokenize=False)
    assert "Omni" not in text, "default system prompt leaked in: always pass our own system message"
    return text


probe = render_prompt(train_rows[0]["prompt"])
full = tok.apply_chat_template(train_rows[0]["prompt"] + train_rows[0]["completion"], tokenize=False)
if not full.startswith(probe):
    log("WARNING template: full conversation does not start with the generation prompt; check masking")
after = full[len(probe):]
log("template_tail", after_completion=after[-60:])
ids_probe = tok(probe, add_special_tokens=False)["input_ids"]
assert not (len(ids_probe) > 1 and ids_probe[0] == ids_probe[1] == tok.bos_token_id), "double BOS"
assert max(tok(full, add_special_tokens=False)["input_ids"]) < 131072, "template token id outside trained rows"


def encode(row):
    p_ids = tok(render_prompt(row["prompt"]), add_special_tokens=False)["input_ids"]
    c_ids = tok(row["completion"][0]["content"], add_special_tokens=False)["input_ids"] + [END]
    ids = p_ids + c_ids
    if len(ids) > a.max_len:
        return None
    return {"input_ids": ids, "labels": [-100] * len(p_ids) + c_ids}


enc = [e for e in map(encode, train_rows) if e]
dropped = len(train_rows) - len(enc)
lens = sorted(len(e["input_ids"]) for e in enc)
log("encoded", kept=len(enc), dropped_too_long=dropped, median_len=lens[len(lens) // 2], max_len=lens[-1])
assert all(any(l != -100 for l in e["labels"]) for e in enc), "a sample has no supervised tokens"
assert all(e["labels"][-1] == END for e in enc), "end-of-turn must be supervised"
sup = [t for t, l in zip(enc[0]["input_ids"], enc[0]["labels"]) if l != -100]
log("mask_check", supervised_head=tok.decode(sup[:40]), supervised_tail=tok.decode(sup[-8:]))


def collate(batch):
    n = max(len(x["input_ids"]) for x in batch)
    ids = torch.full((len(batch), n), PAD)
    lab = torch.full((len(batch), n), -100)
    att = torch.zeros((len(batch), n), dtype=torch.long)
    for i, x in enumerate(batch):
        k = len(x["input_ids"])
        ids[i, :k] = torch.tensor(x["input_ids"])
        lab[i, :k] = torch.tensor(x["labels"])
        att[i, :k] = 1
    return {"input_ids": ids, "labels": lab, "attention_mask": att}


# ---------------------------------------------------------------- model + LoRA (Gate D)
model = AutoModelForCausalLM.from_pretrained(a.base, revision=a.revision, dtype=torch.bfloat16,
                                             attn_implementation="sdpa").to("cuda")
names = {n.split(".")[-1] for n, _ in model.named_modules()}
targets = [t for t in ["q_proj", "k_proj", "v_proj", "o_proj", "up_proj", "down_proj"] if t in names]
log("lora_targets", targets=targets)
model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
model.enable_input_require_grads()
model.config.use_cache = False
model = get_peft_model(model, LoraConfig(r=a.rank, lora_alpha=2 * a.rank, lora_dropout=0.05, bias="none",
                                         task_type="CAUSAL_LM", target_modules=targets))
trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)
total_p = sum(p.numel() for p in model.parameters())
log("params", trainable=trainable, pct=round(100 * trainable / total_p, 3))
assert all(("lora_" in n) for n, p in model.named_parameters() if p.requires_grad), "a base weight is trainable"


# ---------------------------------------------------------------- generation + decision metric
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
    was_training = model.training
    model.eval()
    model.config.use_cache = True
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
    tok.padding_side = "right"
    model.config.use_cache = False
    if was_training:
        model.train()
    return outs


def score(outs, rows):
    gold = [r["label"] for r in rows]
    pred = [(o["answer"] or {}).get("z1_decision", "invalid") for o in outs]
    rec = {}
    for c in ("pay", "not_pay"):
        idx = [i for i, g in enumerate(gold) if g == c]
        rec[c] = sum(pred[i] == c for i in idx) / max(1, len(idx))
    return {"balanced_accuracy": round((rec["pay"] + rec["not_pay"]) / 2, 4),
            "pay_recall": round(rec["pay"], 4), "not_pay_recall": round(rec["not_pay"], 4),
            "false_payments": sum(g == "not_pay" and p == "pay" for g, p in zip(gold, pred)),
            "false_holds": sum(g == "pay" and p == "not_pay" for g, p in zip(gold, pred)),
            "invalid_outputs": pred.count("invalid"), "n": len(gold)}


METRICS = {}
if not a.skip_base_eval:  # R4: prompted base 8B on identical prompts (adapter disabled)
    with model.disable_adapter():
        METRICS["base_8b_val"] = score(generate(val_rows), val_rows)
    log("eval_base", **METRICS["base_8b_val"])

# ---------------------------------------------------------------- training with best-on-val checkpointing
api = HfApi()
create_repo(a.hub_adapter, private=True, exist_ok=True)
create_repo(a.hub_preds, repo_type="dataset", private=True, exist_ok=True)
BEST = {"ba": -1.0, "state": None, "epoch": None}


class EvalAndPush(TrainerCallback):
    def on_epoch_end(self, args, state, control, **kw):
        m = score(generate(val_rows), val_rows)
        m["peak_gb"] = round(torch.cuda.max_memory_allocated() / 2**30, 1)
        METRICS[f"epoch_{round(state.epoch)}_val"] = m
        log("eval_epoch", epoch=state.epoch, **m)
        if m["balanced_accuracy"] > BEST["ba"]:
            BEST.update(ba=m["balanced_accuracy"], epoch=state.epoch,
                        state={k: v.detach().cpu().clone() for k, v in get_peft_model_state_dict(model).items()})
            model.save_pretrained("/tmp/best_adapter")
            api.upload_folder(folder_path="/tmp/best_adapter", repo_id=a.hub_adapter,
                              commit_message=f"epoch {state.epoch}: val BA {m['balanced_accuracy']}")
            log("pushed_adapter", epoch=state.epoch)


class LossGuard(TrainerCallback):
    def on_log(self, args, state, control, logs=None, **kw):
        if logs and "loss" in logs and not math.isfinite(logs["loss"]):
            log("STOP: non-finite loss", logs=logs)
            control.should_training_stop = True


steps_per_epoch = math.ceil(len(enc) / (a.batch * a.accum))
targs = TrainingArguments(
    output_dir="/tmp/out", per_device_train_batch_size=a.batch, gradient_accumulation_steps=a.accum,
    learning_rate=a.lr, num_train_epochs=a.epochs, max_steps=20 if a.smoke else -1,
    lr_scheduler_type="cosine", warmup_ratio=0.03, weight_decay=0.01, max_grad_norm=1.0,
    bf16=True, logging_steps=5, save_strategy="no", report_to="none", seed=a.seed,
    remove_unused_columns=False, dataloader_num_workers=2, group_by_length=True,
)
trainer = Trainer(model=model, args=targs, train_dataset=enc, data_collator=collate,
                  callbacks=[LossGuard()] if a.smoke else [EvalAndPush(), LossGuard()])
log("train_start", steps_per_epoch=steps_per_epoch)
trainer.train()
if a.smoke:  # max_steps ends before an epoch boundary: evaluate and push once
    EvalAndPush().on_epoch_end(targs, trainer.state, None)
log("train_end", peak_gb=round(torch.cuda.max_memory_allocated() / 2**30, 1),
    loss_history=[h.get("loss") for h in trainer.state.log_history if "loss" in h][-10:])

# ---------------------------------------------------------------- restore best, Gate H reload check, inference
set_peft_model_state_dict(model, BEST["state"])
log("best_checkpoint", epoch=BEST["epoch"], val_ba=BEST["ba"])

preds = generate(infer_rows)
with open("/tmp/predictions.jsonl", "w", encoding="utf-8") as f:
    for o in preds:
        f.write(json.dumps(o, ensure_ascii=False) + "\n")
LOG["metrics"] = METRICS
LOG["best"] = {"epoch": BEST["epoch"], "val_ba": BEST["ba"]}
LOG["minutes"] = round((time.time() - T0) / 60, 1)
with open("/tmp/metrics.json", "w", encoding="utf-8") as f:
    json.dump(LOG, f, indent=1, default=str)
for name in ("predictions.jsonl", "metrics.json"):
    api.upload_file(path_or_fileobj=f"/tmp/{name}", path_in_repo=name, repo_id=a.hub_preds, repo_type="dataset")
log("DONE", minutes=LOG["minutes"], valid_outputs=sum(o["answer"] is not None for o in preds), n=len(preds))
