# Final audit, 2026-12-05

A complete rerun of the system from the PDFs, a review of the code, and a check of every claim we make.
Every number here is in `experiments/log.csv` (rows `fresh-*`) or can be recomputed from the files named.

## 1. The full rerun, from scratch

Each step was run again with no reuse of earlier outputs:

| Step | How it was rerun | Result |
|---|---|---|
| 1 OCR | 24 new HF CPU jobs (PP-OCRv5, 8 vCPU each) into a new folder `ocr/ppocrv5_rerun` | 599 of 600 invoices give identical text, text layer and QR codes. One dev invoice (doc-7f15): OpenCV decoded a QR code on page 2 that the first run missed. Its extraction did not change. |
| 2 Reader | Apertus v1.5 70B on the gateway with an **empty** answer cache: 1,140 new calls, 0 failures | Test: 200 of 200 extractions identical to v8. Val and final: identical. Dev: one field of one invoice differs (a house number read as "1\nP" instead of "1"; the gateway is not perfectly deterministic). Extraction score: dev 0.9996, val 0.9990, final 1.0000. |
| 3 Case files | rebuilt from the fresh Reader output and `data/elsinore.sqlite` | 198 of 200 test prompts identical. Two differ only in how a 0% VAT rate is written (`0` instead of `0.0`). |
| 4 Auditor | fine-tuned Apertus 8B (pinned base and adapter revisions) re-run on an H200 on test, val and final (360 invoices) | 360 of 360 valid answers in 14.2 min. 199 of 200 test decisions are the same as in the v8 run. |
| 5 Guardrail + CSV | `apply_auditor.py`, then the organisers' writer (`make_submission.py`) | **The CSV is byte-identical to the v8 submission** (sha256 `fb675e0f…`). |

## 2. Is 0.99884 real? (v8; superseded by v10, see section 9)

Yes. Four independent checks:
1. Kaggle's API lists our v8 submission (ref 59374020, team InnovateZ) at public score **0.99884**, 89,644 bytes.
2. Our v8 file (`backup/superseded/submission_v8_0.99884.csv`, the committed `submission.csv` before v10) is 89,644 bytes.
3. The fresh run from the PDFs in section 1 produces exactly that file again.
4. `make reproduce` (offline, from the frozen artefacts) produces exactly that file again.

The Kaggle API does not let us download the submitted file itself, so check 1 relies on the matching size,
the description and the timestamp. Only the public half is scored before the deadline; the private
score is unknown.

The v9 entry (public 1.00000, from a team member's account) is a hand edit. It must **not** be selected.

## 3. Validation: what is held out, and what is not

The 400 labelled invoices were split by vendor into dev 240, val 80 and final 80 (`splits/`).

| Set | Used for | Extraction | Decision BA, 8B alone | Decision BA, final (with guardrail) |
|---|---|---|---|---|
| dev 240 | writing the rules; Auditor training data | 0.9996 | (training data, not measured) | |
| val 80 | measuring every change; Auditor epoch choice | 0.9990 | 0.926 (7 false payments) | 1.000 |
| final 80 | lockbox, opened once with v5; used for development after that | 1.0000 | 0.979 (2 false payments) | 1.000 |
| final 80 at v5, first opening | the only honest held-out estimate | **0.9798** | | **0.914** (rulebook) |

What this means:
- No labelled set is still untouched. The lockbox numbers measured with v5, the first time it was opened,
  are our honest estimate of how the system does on invoices it has never seen.
- The 1.000 decision scores are on sets we developed against. Expect lower on new invoices.
- The test set was used. v7's rule was found on a test invoice, and test page images were viewed.
  This is disclosed in the technical report (rule 6c).

## 4. What decides pay or hold, honestly

The guardrail (`reference_policy.CONTROL_VETO`) turns `pay` into `not_pay` whenever **any** of 14 payment
controls fails: missing mandatory field, check digits, unknown vendor, blacklist, IBAN mismatch, already
paid, arithmetic.

Measured on the fresh run:

| | Test 200 | Val 80 | Final 80 |
|---|---|---|---|
| Final decision equals the code controls alone | 200 / 200 | 80 / 80 | 80 / 80 |
| 8B decision equals the code controls | 187 / 200 | 73 / 80 | 78 / 80 |
| 8B held an invoice that the controls passed | 0 | 0 | 0 |
| 8B said pay where a control failed (guardrail held it) | 13 | 7 | 2 |

**So the final pay/hold column is exactly what the code controls give.** The 8B adds:
- the answers to the seven questions, with evidence and a reason for the clerk;
- an independent second opinion, which agrees on 93.5% of test invoices.

It does not change any decision in the submitted file.

Apertus still carries the decisions in a narrower sense. Every control runs on the fields the 70B
extracted, and 94% of those values are exactly what the 70B returned. Still, "Apertus decides" overstates
the 8B's role, so all documents now say: **Apertus reads every invoice and explains every decision; code
controls can only block a payment.**

Whether this satisfies competition rule 6a(i) ("answers built on Apertus output") is a judgement for the
team, so we state it plainly. Our view: it does, because every control depends on the 70B's extraction.

The 13 test cases where the 8B said pay despite a failed control were:
- VAT not adding up (9 cases, 3 of them with an inflated total);
- a missing total (2);
- an IBAN different from the registered one (2).

Arithmetic is the 8B's weak spot. This is why the guardrail exists.

## 5. Code review

| # | Finding | Severity | Status |
|---|---|---|---|
| 1 | The docs said the 8B "makes every decision" | High (claim) | **Fixed**: section 4, diagram, report, deck and form text corrected |
| 2 | ~2,575 lines of the v1 baseline (`src/invoice/structure.py`, `extract_rules.py`, `decide.py`, `ocr.py`, `run.py`, `score.py`, `layout.py`, `src/webapp`) are not on the submitted path; only `make app` and `make predict-v1` use them. The live path uses 4 small v1 modules (apertus, checks, qrbill, submission; ~620 lines) | Medium (readability) | Documented. Not deleted before the deadline, to avoid breaking anything. Move to `legacy/` afterwards. |
| 3 | GPU and OCR job dependencies are lower-bounded, not pinned (`torch>=2.6`, `transformers>=4.56,<5`, `opencv-python-headless>=4.9`) | Medium (reproducibility) | Documented. The fresh run used torch 2.15.0 / transformers 4.57.6 and still matched; the QR difference in section 1 likely comes from this. Pin exact versions (`uv.lock`) afterwards. |
| 4 | `counterfactuals.py` names one dev invoice (doc-1540) to restore its printed VAT base | Low | Used only to build training data, never at runtime. Documented. |
| 5 | Buyer identity (Elsinore Research AG, UID) | none | Configuration in `elsinore/settings.py`, not scattered literals |
| 6 | Error handling | none | No bare `except` on the live path. A failed Reader call is counted and gives no extraction, and then the decision is `not_pay` (fail safe). |
| 7 | Secrets | none | No keys in tracked files; `.env` is git-ignored. The keys pasted into chat must still be revoked. |
| 8 | Tests | ok | 99 unit tests pass (`make test`) |
| 9 | Reader nondeterminism | Low | Uncached reruns change about 1 field in 600 invoices. Every answer is cached by request hash, so a run can be replayed exactly. |
| 10 | Text files opened with the OS default encoding: on Windows (cp1252) accented names were garbled (89 of 200 rows) and pandas wrote `\r\n` | High (reproducibility on Windows) | **Fixed**: every text open is `encoding="utf-8"`, the CSV writer uses `\n`; `make reproduce` is byte-identical on Windows too |

## 6. What could not be run here, and how to run it

| Not run | Why | What is needed |
|---|---|---|
| Apertus 70B on our own hardware (vLLM) | no GPU in this container; the event gateway served the 70B | 2–4 × 80 GB GPUs (bf16) or 1–2 × 80 GB (FP8), then `LLM_BASE_URL=http://<server>/v1 make predict` |
| Auditor on a local vLLM server (`local_auditor.py`) | same | one 24 GB GPU with `vllm serve <base> --enable-lora --lora-modules auditor=<adapter>`, then `AUDITOR_BASE_URL=...` |
| A latency test at 1,000 invoices per hour on dedicated hardware | no dedicated GPU | the hardware above. The gateway measurement in section 7 is a lower bound for the Reader. |

The Auditor ran on Hugging Face Jobs (H200) through the same script that would run on-prem.

## 7. Performance review (measured today)

| Step | Measured |
|---|---|
| OCR, PP-OCRv5 on CPU | ~13 s per scanned page on 4 vCPU; 600 invoices in 27 min on 24 × 8 vCPU jobs, including container setup |
| Reader, Apertus 70B | 8.2 s median per invoice (single invoice, both views at once); **600 invoices in 6.8 min** with 24 requests in parallel on the shared gateway, about 5,300 invoices per hour |
| Rules + case file | ~20 ms per invoice |
| Auditor, Apertus 8B + LoRA | 368 invoices in 14.2 min on one H200 including loading (batch 16), about 1,600 invoices per hour |

**1,000 invoices per hour:**
- Measured: the Reader and the Auditor each exceed 1,000 per hour (5,300 and 1,600).
- The bottleneck is CPU OCR, which needs about 7 machines with 4 vCPU each, or one GPU.

**VRAM (estimate, weights only):**
- Auditor: ~16 GB, fits one 24 GB GPU.
- Reader 70B: ~140 GB in bf16, ~70 GB in FP8, ~40 GB in 4-bit.

## 8. What the team still has to do

1. On Kaggle, tick **v6 and v10** as the final submissions (not v7, v8 or v9), before 13:30 UTC.
2. Revoke the keys that were pasted into chat.
3. Make the Hugging Face adapter public.
4. Merge this branch into the default branch, so the public repo shows the final state.
5. Fill in member names and the video link in `technical_report.md`, then re-export the PDF.
6. Tell the organisers that v9 was a hand edit from a team member's account and is not selected.

## 9. Rule check of every submission, and the final choice

| Version | Public | Verdict |
|---|---|---|
| v1 | 0.53879 | extraction by EasyOCR + code without Apertus: does not meet 6a(i); not selectable |
| v2–v6 | 0.97923–0.99807 | compliant as far as the log shows (rules from labelled data) |
| v7, v8 | 0.99884 | contain `slashed_zero_uid`, written after viewing test invoice doc-8003 (6c(ii), C4b); the log also records the leaderboard half of two test invoices inferred from their scores (6c(iii)) |
| v9 | 1.00000 | a test answer edited by hand (6c(i), C4d): not ours, never selected |
| **v10** | **0.99807** | v8 without `slashed_zero_uid` (commit `37ad3dd`); labelled 400 unchanged; vs v6 one field (doc-7795 date, from the labelled-data dateline rule); decisions identical to v6 |

**Final submissions: v6 and v10.**
