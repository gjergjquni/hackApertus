.PHONY: help uv install download-data lint format test score predict evaluate reproduce reproduce-writer freeze \
	ocr-local read audit-prompts audit-local decide submission check-submission unit app \
	ocr predict-v1 evaluate-v1 ocr-jobs ocr-pull audit-prompts-push audit-job audit-pull
export PATH := $(HOME)/.local/bin:$(PATH)
COMPETITION ?= hackapertus-artificialy
GROUND_TRUTHS ?= data/train.csv
PREDICTIONS ?= train_submission.csv
ONLY_SUBMITTED ?= false

help: # list the commands
	@awk -F ':.*# ' '/^[a-z0-9-]+:.*# /{printf "%-19s %s\n", $$1, $$2}' Makefile

uv: # install uv, unless it is there
	@command -v uv > /dev/null || curl -LsSf https://astral.sh/uv/install.sh | sh

install: uv # install the dependencies into .venv
	uv sync

download-data: # download the data of the competition from Kaggle into data/
	uv run kaggle competitions download $(COMPETITION) -p data
	uv run python -m zipfile -e data/$(COMPETITION).zip data
	rm data/$(COMPETITION).zip

lint: # check the code with ruff
	uv run ruff check

format: # format the code with ruff
	uv run ruff format

test: # run the tests of utils/, and yours if you add them to tests/
	uv run pytest tests

score: # score your train PREDICTIONS, against train's GROUND_TRUTHS; ONLY_SUBMITTED=true leaves out the invoices you did not predict
	uv run python -m utils.score "$(PREDICTIONS)" "$(GROUND_TRUTHS)" $(if $(filter true,$(ONLY_SUBMITTED)),--only-submitted)

# ==== The shipped system (ELSINORE, docs/SYSTEM.md) ====================================================
# PDFs -> PP-OCRv5 (CPU) -> Apertus-70B Reader -> case file -> fine-tuned Apertus-8B Auditor -> guardrail -> CSV.
# Production / judge path = everything below this line up to the "dev-time cloud" block: it runs on one
# machine, and the only network call is the Reader's (and Auditor's) LLM endpoint, which on-prem is a
# vLLM server on the same network. Configuration: .env.example.
SPLIT ?= test
PY ?= python3
LOCAL_OCR ?= out/ocr/local
OCR_DIR ?= $(LOCAL_OCR)
OCR_PROCS ?= 3
AUDITOR ?= apertus
SUBMISSION_OUT ?= submission.csv
EVAL_IDS ?= splits/val.txt

predict: # on-prem, end to end: data/test/*.pdf -> out/submission.csv, compared with the committed one (AUDITOR=apertus|rulebook)
	$(MAKE) ocr-local read audit-prompts audit-local decide submission SPLIT=test OCR_DIR=$(LOCAL_OCR) SUBMISSION_OUT=out/submission.csv
	@cmp -s out/submission.csv submission.csv && echo "out/submission.csv is byte-identical to submission.csv" \
	  || echo "out/submission.csv differs from the committed submission.csv (see technical_report.md, Reproducibility)"

reproduce: # offline: rebuild submission.csv from artefacts/test and check it is byte-identical (no model, no network)
	$(PY) scripts/reproduce.py

reproduce-writer: # offline: the committed submission.csv goes through the CSV writer and comes out byte-identical
	$(PY) scripts/reproduce.py --writer-only

freeze: # team only: copy this run's intermediates (Reader CSV, audit trail, OCR, Reader cache) into artefacts/test
	$(PY) scripts/reproduce.py --freeze

ocr-local: $(LOCAL_OCR)/$(SPLIT).jsonl # 1. PP-OCRv5 on this machine's CPU: data/$(SPLIT)/*.pdf -> $(LOCAL_OCR)/$(SPLIT).jsonl

$(LOCAL_OCR)/%.jsonl:
	uv run scripts/ocr_job.py --pdf-root data --splits $* --procs $(OCR_PROCS) --out $@.part $(if $(OCR_IDS),--ids $(OCR_IDS))
	mv $@.part $@

read: # 2. Apertus-70B Reader on LLM_BASE_URL: OCR -> out/rd_$(SPLIT).csv (answers cached in cache/reader)
	$(PY) scripts/reader.py --ocr $(OCR_DIR)/*.jsonl --split $(SPLIT) --out out/rd_$(SPLIT).csv

audit-prompts: # 3. case files (company records) + Auditor prompts, written locally: data/sft_rd/infer_$(SPLIT).jsonl
	$(PY) scripts/make_prompts.py --reader out/rd_$(SPLIT).csv --split $(SPLIT) --out data/sft_rd/infer_$(SPLIT).jsonl

audit-local: # 4. Auditor: AUDITOR=apertus (fine-tuned 8B on AUDITOR_BASE_URL) or AUDITOR=rulebook (fallback, not Apertus)
	$(PY) scripts/local_auditor.py --backend $(AUDITOR) --infer data/sft_rd/infer_$(SPLIT).jsonl --out out/preds_rd/preds_$(SPLIT).jsonl

decide: # 5. Auditor answers + guardrail (code can only block) -> out/audit_trail.jsonl
	$(PY) scripts/apply_auditor.py --preds out/preds_rd/preds_$(SPLIT).jsonl --infer data/sft_rd/infer_$(SPLIT).jsonl --val data/sft_rd/val.jsonl

submission: # 6. $(SUBMISSION_OUT), written and read back with the organisers' reader
	$(PY) scripts/make_submission.py --reader out/rd_$(SPLIT).csv --trail out/audit_trail.jsonl --out $(SUBMISSION_OUT)

check-submission: # read $(SUBMISSION_OUT) back with the organisers' reader
	uv run python -m invoice.submission check $(SUBMISSION_OUT)

evaluate: # extraction on the held-out val split (80 train invoices, splits/val.txt), organisers' Scorer
	$(MAKE) ocr-local SPLIT=train OCR_IDS=$(EVAL_IDS) LOCAL_OCR=out/ocr/eval
	$(PY) scripts/reader.py --ocr out/ocr/eval/train.jsonl --ids $(EVAL_IDS) --out out/rd_eval.csv
	$(PY) scripts/score_extraction.py out/rd_eval.csv

unit: # offline unit tests of the Reader
	$(PY) -m pytest -q tests/test_reader.py

app: # the local web app (v1 pipeline: EasyOCR + deterministic structuring; no Apertus)
	uv run python -m webapp.server

# ==== Legacy v1 baseline (src/invoice): EasyOCR + Apertus vision. NOT the submitted system ===============
ocr: # v1: EasyOCR the PDFs of data/$(SPLIT) into ocr_output/$(SPLIT)
	uv run python -m invoice.ocr data/$(SPLIT) ocr_output/$(SPLIT)

predict-v1: # v1 baseline: PDFs -> out/submission_v1.csv (dev 60: 0.756 with MODE=rules, docs/EXPERIMENTS.md)
	uv run python -m invoice.pipeline --split test --mode $(or $(MODE),apertus) --out out/submission_v1.csv

evaluate-v1: # v1 baseline on the 60-invoice dev split of docs/splits/dev_ids.txt; MODE=rules for the rules-only run
	uv run python -m invoice.pipeline --split train --ids docs/splits/dev_ids.txt --mode $(or $(MODE),apertus) --score --out out/dev_$(or $(MODE),apertus).csv

# ==== Dev-time cloud (Hugging Face Jobs). NOT the production data flow ====================================
# These targets UPLOAD invoices, OCR text and case files (incl. company records) to the private HF dataset
# $(DATASET) and run on HF hardware. They were used during the event for speed (24 CPU jobs, an H200);
# technical_report.md, "Data flow", says so. HF_TOKEN required.
DATASET ?= aaaaardi/elsinore-sft
CLOUD_OCR_DIR ?= out/ocr/shards
BASE_REV ?= c0e7eeb69c55c7810c91de3a1f97dde4d4b14b01
ADAPTER ?= aaaaardi/apertus-v1.5-8b-elsinore-auditor
ADAPTER_REV ?= 8fb7851c5559bd6d81c8f31c7cbc7394083fd38c
PREDS_REPO ?= aaaaardi/elsinore-auditor-preds
HF := HF_HUB_DISABLE_XET=1 hf
# where ocr-jobs writes and ocr-pull reads the OCR shards (v8 was built from ocr/ppocrv5)
HUB_OCR_DIR ?= ocr/ppocrv5

ocr-jobs: # (cloud) OCR every PDF already uploaded to the HF dataset, on 24 CPU jobs (~15 min, ~0.20 USD)
	DATASET=$(DATASET) HUB_OCR_DIR=$(HUB_OCR_DIR) scripts/launch_ocr_jobs.sh

ocr-pull: # (cloud) download the OCR shards into $(CLOUD_OCR_DIR); then make read OCR_DIR=$(CLOUD_OCR_DIR)
	$(HF) download $(DATASET) --repo-type dataset --include "$(HUB_OCR_DIR)/*" --local-dir out/ocr/hub
	mkdir -p $(CLOUD_OCR_DIR) && cp out/ocr/hub/$(HUB_OCR_DIR)/*.jsonl $(CLOUD_OCR_DIR)/

audit-prompts-push: audit-prompts # (cloud) upload the case files + prompts to the HF dataset for audit-job
	$(HF) upload $(DATASET) data/sft_rd sft_rd --repo-type dataset

audit-job: # (cloud) fine-tuned Apertus-8B Auditor on an H200 HF Job (~20 min, ~1.6 USD); then audit-pull
	hf jobs run --flavor h200 --timeout 40m -s HF_TOKEN -v hf://datasets/$(DATASET):/repo \
	  ghcr.io/astral-sh/uv:python3.12-bookworm uv run /repo/scripts/infer_job.py \
	  --val /repo/sft_rd/val.jsonl --infer /repo/sft_rd/infer_$(SPLIT).jsonl --revision $(BASE_REV) \
	  --adapter $(ADAPTER) --adapter-revision $(ADAPTER_REV) --hub-preds $(PREDS_REPO) --out-name preds_$(SPLIT).jsonl

audit-pull: # (cloud) download the HF Job's Auditor answers into out/preds_rd; then make decide submission
	$(HF) download $(PREDS_REPO) preds_$(SPLIT).jsonl --repo-type dataset --local-dir out/preds_rd
