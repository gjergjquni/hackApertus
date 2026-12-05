# Frozen artefacts of the v8 submission (`make reproduce`)

| File | What it is | Where it comes from |
|---|---|---|
| `rd_test.csv` | Reader output: one extraction per test invoice | the extractions of the submitted v8 `submission.csv`, exactly; `vat_rows` from a 2026-12-05 cached rerun of the same Reader where its extraction equals v8's (198 of 200), else empty |
| `preds_test.jsonl` | answers of the fine-tuned Apertus 8B Auditor (base `andreasmartin/apertus-v1.5-8b-text@c0e7eeb6`, LoRA `aaaaardi/apertus-v1.5-8b-elsinore-auditor@8fb7851c`) | HF dataset `aaaaardi/elsinore-auditor-preds`, `preds_fresh_all.jsonl` (the fresh H200 run of `docs/FINAL_AUDIT.md`), test rows |
| `audit_trail.jsonl` | per invoice: the 8B's decision, the guardrail's vetoes, the final decision and the reason for the clerk | `scripts/apply_auditor.py` on those answers and the v8 case files (`aaaaardi/elsinore-sft`, `sft_fresh/infer_test.jsonl`); its 200 decisions equal the submitted ones |

`make reproduce` results on 2026-12-05: level 1 (writer) byte-identical to `submission.csv`; level 3 (case
files rebuilt from `data/elsinore.sqlite` + guardrail) the same 200 decisions; level 2 (Reader replayed from
its answer cache) skipped, because the answer cache of the v8 run is not in this repository. These files
do not prove the Reader step offline; `docs/FINAL_AUDIT.md` section 1 describes the uncached rerun that did.
