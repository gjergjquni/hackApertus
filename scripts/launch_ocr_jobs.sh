#!/usr/bin/env bash
# OCR every PDF under pdf/<split>/ of the HF dataset with PP-OCRv5, on SHARDS CPU jobs in parallel.
# Each job writes ocr/<OCR_DIR>/shardKK-of-NN.jsonl back to the dataset (see scripts/ocr_job.py).
#   DATASET=org/elsinore-sft SHARDS=24 scripts/launch_ocr_jobs.sh
set -euo pipefail
: "${DATASET:?set DATASET=org/name of the HF dataset holding pdf/ and scripts/}"
SHARDS=${SHARDS:-24}
for k in $(seq 0 $((SHARDS - 1))); do
  hf jobs run --detach --name "elsinore-ocr-$k" --flavor cpu-upgrade --timeout 60m -s HF_TOKEN \
    -v "hf://datasets/$DATASET:/repo" ghcr.io/astral-sh/uv:python3.12-bookworm \
    bash -c "apt-get update -qq && apt-get install -y -qq libgl1 libglib2.0-0 >/dev/null && \
             uv run /repo/scripts/ocr_job.py --pdf-root /repo/pdf --shard $k --shards $SHARDS --hub $DATASET --hub-dir ${HUB_OCR_DIR:-ocr/ppocrv5}"
done
