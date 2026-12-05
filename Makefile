.PHONY: help uv install download-data lint format test score ocr predict evaluate check-submission app
export PATH := $(HOME)/.local/bin:$(PATH)
COMPETITION ?= hackapertus-artificialy
GROUND_TRUTHS ?= data/train.csv
PREDICTIONS ?= train_submission.csv
ONLY_SUBMITTED ?= false

help: # list the commands
	@awk -F ':.*# ' '/^[a-z-]+:.*# /{printf "%-14s %s\n", $$1, $$2}' Makefile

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

# ---- our pipeline (see technical_report.md) ---------------------------------------------
SPLIT ?= test
MODE ?= apertus

ocr: # OCR the PDFs of data/$(SPLIT) into ocr_output/$(SPLIT) (resumes where it stopped)
	uv run python -m invoice.ocr data/$(SPLIT) ocr_output/$(SPLIT)

predict: # PDFs -> out/submission.csv with Apertus (needs LLM_NAME, LLM_BASE_URL, LLM_API_KEY)
	uv run python -m invoice.pipeline --split test --mode $(MODE)

evaluate: # dev split of train (60 invoices), scored with the organisers' scorer; MODE=rules for the baseline
	uv run python -m invoice.pipeline --split train --ids docs/splits/dev_ids.txt --mode $(MODE) --score --out out/dev_$(MODE).csv

check-submission: # read out/submission.csv back with the organisers' reader
	uv run python -m invoice.submission check out/submission.csv

app: # the local web app: upload invoices, follow each stage, download the validated JSON
	uv run python -m webapp.server

# ---- ELSINORE pipeline v2: PDFs -> PP-OCRv5 -> Apertus-70B Reader -> fine-tuned Apertus-8B Auditor -------
# See docs/SYSTEM.md. Gateway: LLM_BASE_URL, LLM_API_KEY. HF Jobs: HF_TOKEN. Stages are resumable:
# each reads the previous stage's files.
DATASET ?= aaaaardi/elsinore-sft
OCR_DIR ?= out/ocr/shards
BASE_REV ?= c0e7eeb69c55c7810c91de3a1f97dde4d4b14b01
ADAPTER ?= aaaaardi/apertus-v1.5-8b-elsinore-auditor
ADAPTER_REV ?= 8fb7851c5559bd6d81c8f31c7cbc7394083fd38c
PREDS_REPO ?= aaaaardi/elsinore-auditor-preds
HF := HF_HUB_DISABLE_XET=1 hf

ocr-jobs: # 1. OCR all PDFs of the HF dataset on 24 CPU jobs (~15 min, ~0.20 USD)
	DATASET=$(DATASET) scripts/launch_ocr_jobs.sh

ocr-pull: # 1b. download the OCR shards into $(OCR_DIR)
	$(HF) download $(DATASET) --repo-type dataset --include "ocr/ppocrv5/*" --local-dir out/ocr/hub
	mkdir -p $(OCR_DIR) && cp out/ocr/hub/ocr/ppocrv5/*.jsonl $(OCR_DIR)/

read: # 2. Apertus-70B reads every invoice of SPLIT (test: data/submission.csv ids) -> out/rd_$(SPLIT).csv
	python3 scripts/reader.py --ocr $(OCR_DIR)/*.jsonl --split $(SPLIT) --out out/rd_$(SPLIT).csv

audit-prompts: # 3. case files + Auditor prompts from the readings (val with labels for the reload check)
	python3 scripts/make_prompts.py --reader out/rd_$(SPLIT).csv --split $(SPLIT) --out data/sft_rd/infer_$(SPLIT).jsonl
	$(HF) upload $(DATASET) data/sft_rd sft_rd --repo-type dataset

audit-job: # 4. fine-tuned Apertus-8B Auditor on an H200 HF Job (~20 min, ~1.6 USD)
	hf jobs run --flavor h200 --timeout 40m -s HF_TOKEN -v hf://datasets/$(DATASET):/repo \
	  ghcr.io/astral-sh/uv:python3.12-bookworm uv run /repo/scripts/infer_job.py \
	  --val /repo/sft_rd/val.jsonl --infer /repo/sft_rd/infer_$(SPLIT).jsonl --revision $(BASE_REV) \
	  --adapter $(ADAPTER) --adapter-revision $(ADAPTER_REV) --hub-preds $(PREDS_REPO) --out-name preds_$(SPLIT).jsonl

decide: # 5. Auditor answers + guardrail -> out/audit_trail.jsonl
	$(HF) download $(PREDS_REPO) preds_$(SPLIT).jsonl --repo-type dataset --local-dir out/preds_rd
	python3 scripts/apply_auditor.py --preds out/preds_rd/preds_$(SPLIT).jsonl --infer data/sft_rd/infer_$(SPLIT).jsonl --val data/sft_rd/val.jsonl

submission: # 6. submission.csv (validated with the organisers' reader)
	python3 scripts/make_submission.py --reader out/rd_$(SPLIT).csv --trail out/audit_trail.jsonl --out submission.csv

unit: # offline unit tests of the Reader
	python3 -m pytest -q tests/test_reader.py
