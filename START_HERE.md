# START HERE: run the ELSINORE invoice auditor on a new machine

Team InnovateZ. Everything needed to rebuild the final submission from this repository, on any Linux machine or cloud.

**Final submissions:** **v10** (`submission.csv`, Kaggle public 0.99807, commit `37ad3dd`) and **v6**
(`backup/submission_v6_0.99807.csv`, Kaggle public 0.99807).

**Never submit:**
- v7 or v8: they contain a rule written after viewing a test invoice.
- v9: edited by hand.
- Any CSV you edited by hand, or any change made because of something seen on a test invoice (rules 6c, C4b).

---

## 1. What you need

| What | Needed for | Where it comes from |
|---|---|---|
| Linux, `git`, Python 3.10–3.12, [`uv`](https://docs.astral.sh/uv/) (`make uv` installs it) | everything | |
| **Kaggle API token**, competition rules accepted | downloading `data/` (PDFs, `elsinore.sqlite`, `train.csv`) | kaggle.com → Settings → API → `KAGGLE_API_TOKEN` |
| **Apertus v1.5 70B endpoint** (OpenAI-compatible) | step 4, the Reader | the Hack Apertus gateway (URL + key), or your own vLLM server (`.env.example`) |
| **Apertus v1.5 8B + our LoRA on a GPU** (24 GB or more); accept the gated base model's terms once on its Hugging Face page (automatic approval) | step 6, the Auditor | your own GPU with vLLM, or Hugging Face Jobs (`HF_TOKEN`, paid, ~1.5 USD per run on an H200) |
| 4+ CPU cores | step 3, OCR | ~30 s per invoice on 4 vCPU, so ~1.5–2 h for the 200 test invoices; more cores are faster |

**Models (all open weights, pinned):**

| Model | Revision | Role |
|---|---|---|
| `swiss-ai/Apertus-v1.5-70B` (gateway id `apertus-v1-5-70b`) | | Reader: extracts the fields |
| `andreasmartin/apertus-v1.5-8b-text` | `c0e7eeb69c55c7810c91de3a1f97dde4d4b14b01` | Auditor base |
| [`aaaaardi/apertus-v1.5-8b-elsinore-auditor`](https://huggingface.co/aaaaardi/apertus-v1.5-8b-elsinore-auditor) (public) | `8fb7851c5559bd6d81c8f31c7cbc7394083fd38c` | Auditor LoRA: seven-question checklist and reason |
| `PaddlePaddle/PP-OCRv5_mobile_det`, `latin_PP-OCRv5_mobile_rec` (paddleocr 3.8.0) | downloaded automatically | OCR of scans and photos |

## 2. Get the code and the data

```bash
git clone --branch claude/wonderful-mendel-5sg1nt https://github.com/gjergjquni/hackApertus.git
cd hackApertus
make install                       # uv sync into .venv
export KAGGLE_API_TOKEN=<your token>
make download-data                 # -> data/test/*.pdf (200), data/train/*.pdf (400), data/elsinore.sqlite, data/train.csv
```

## 3. Check that everything is in place (offline, no keys, ~1 min)

```bash
uv run pytest tests                # 98 tests (on Windows the organisers' scoring_test has 1 path-format failure)
make reproduce                     # rebuilds submission.csv from artefacts/test/: expect "IDENTICAL" on levels 1, 2 and 3
```

`make reproduce` replays the committed OCR, the 70B answers (`artefacts/test/reader_cache`) and the
Auditor answers through the real code. If it prints IDENTICAL three times, the installation is correct.

## 4. Full run from the PDFs

Set the endpoints once:

```bash
cp .env.example .env               # fill in LLM_BASE_URL, LLM_API_KEY (and AUDITOR_* for a local GPU)
set -a; . ./.env; set +a
```

Then run the steps in order. Each writes to `out/` or `data/sft_rd/`:

```bash
make ocr-local SPLIT=test OCR_PROCS=4                    # 1. PP-OCRv5 on CPU -> out/ocr/local/test.jsonl
make read SPLIT=test OCR_DIR=out/ocr/local               # 2. Apertus 70B Reader -> out/rd_test.csv
make audit-prompts SPLIT=test                            # 3. case files from data/elsinore.sqlite -> data/sft_rd/infer_test.jsonl
```

Step 4 is the Auditor. Choose **one** option.

- **Option A: your own GPU.** Start vLLM with the commands in `.env.example`, then:
  ```bash
  make audit-local SPLIT=test
  ```
- **Option B: Hugging Face Jobs.** This needs `HF_TOKEN` with write access to the two datasets below. To use your own datasets
  instead, pass `DATASET=<you>/<name> PREDS_REPO=<you>/<name>`, and first upload `scripts/infer_job.py` (as
  `scripts/infer_job.py`) and the labelled `sft_rd/val.jsonl` (make it with `scripts/make_prompts.py --labels`) to `DATASET`.
  ```bash
  make audit-prompts-push SPLIT=test                     # uploads the prompts to $(DATASET)
  make audit-job SPLIT=test                              # H200, ~15 min
  make audit-pull SPLIT=test                             # -> out/preds_rd/preds_test.jsonl
  ```

Then:

```bash
make decide SPLIT=test                                   # 5. guardrail (code can only block a payment) -> out/audit_trail.jsonl
make submission SPLIT=test SUBMISSION_OUT=out/submission.csv   # 6. organisers' writer, read back and checked
cmp out/submission.csv submission.csv && echo identical
```

Or steps 1–6 in one command, with a local GPU: `make predict` (without a GPU: `make predict AUDITOR=rulebook`;
then the decisions are the code controls, not Apertus, and the audit trail says so).

### What to expect
- **Exactly the final file:** the 70B runs on a shared server and is not perfectly deterministic. To get
  `submission.csv` byte for byte, replay our recorded answers by running step 2 with:
  ```bash
  export ELSINORE_LLM_CACHE=$PWD/artefacts/test/reader_cache
  ```
  This is what `make reproduce` checks.
- **Fully fresh run** (empty cache): our own reruns matched on 199–200 of 200 invoices. One test invoice can
  come back with a different field (e.g. a PO number as the invoice number). That is model variation, not
  a bug. **Do not fix it by hand.**
- If a Reader call fails, the log prints `"failed": N`. Run `make read` again: answers are cached, so only
  the failed invoices are retried. Dropped connections are retried automatically (fixed on 2026-12-05).

## 5. Optional: scores on the labelled invoices

```bash
make evaluate                       # Reader on the 80 val invoices, organisers' scorer (expect ~0.999)
```

## 6. Where things are

| Path | What |
|---|---|
| `src/elsinore/` | the submitted system: Reader (`reader/`), case file, Auditor, guardrail (`reference_policy.py`) |
| `scripts/` | one script per step (`ocr_job.py`, `reader.py`, `make_prompts.py`, `infer_job.py` / `local_auditor.py`, `apply_auditor.py`, `make_submission.py`, `reproduce.py`) |
| `src/invoice/`, `src/webapp/` | v1 baseline, not used by the submission except 4 helper modules (check digits, QR, JSON, CSV writer) |
| `artefacts/test/` | frozen intermediates of the final run, for `make reproduce` |
| `technical_report.md`, `InnovateZ_Report.pdf` | technical report (≤6 pages) |
| `pitch/deck.html`, `InnovateZ_Pitch.pdf` | pitch deck (10 slides) |
| `docs/FINAL_AUDIT.md` | full rerun, rule check of every submission, code review, performance |
| `docs/HOW_IT_WORKS_AND_WHATS_NEXT.md` | plain explanation and answers to the organisers' questions |
| `experiments/log.csv` | every run and score, failures included |
| `backup/` | final and superseded submission files (`backup/README.md`) |

## 7. Known limitations (also in the report)
- The 70B on a shared gateway varies slightly between runs (above).
- Cloud-job dependencies have lower bounds, not exact pins; an OCR rerun once decoded one extra QR code (no effect on the extracted fields).
- No labelled set is untouched any more. The honest estimate on unseen invoices is extraction 0.98 and decisions 0.91 (v5 lockbox).
