# Technical report — ELSINORE invoice auditor, InnovateZ

A deeper write-up than the README: what we built, how it works, and what the numbers say.
The long version, with every grounding rule, is [docs/SYSTEM.md](docs/SYSTEM.md); every run, including
the failures, is a row of [experiments/log.csv](experiments/log.csv).

- **Challenge partner:** Artificialy
- **Challenge:** To Pay, or Not to Pay, that is the question
- **Event:** On-site Basel
- **Team:** InnovateZ: Jeta, Gjergj, Egzona, Ardi, Olta
- **Demo video:** https://youtu.be/zMRgCw7jNH0
- **Code:** https://github.com/gjergjquni/hackApertus (public; code Apache-2.0, docs CC-BY-4.0)
- **Fine-tuned model (HF hub):** https://huggingface.co/aaaaardi/apertus-v1.5-8b-elsinore-auditor (revision `8fb7851c5559bd6d81c8f31c7cbc7394083fd38c`, public)

## 1. Summary

For each invoice (born-digital PDF, scan or phone photo; DE/FR/IT/EN) the system extracts the printed
fields and decides `pay` / `not_pay`. **Apertus reads every invoice and explains every decision**:
Apertus v1.5 70B extracts the fields (94% of the test field values are exactly what it returned), and a
fine-tuned Apertus v1.5 8B answers a seven-question audit checklist with evidence and a reason. Code supplies
facts (OCR, check digits, lookups in the company records, arithmetic), keeps every extracted value grounded
in what is printed, and runs 14 payment controls on the extracted fields that can only block a payment, never
approve one. In the submitted file the pay/hold column equals those controls on all 200 invoices; the 8B
agrees on 187 and never holds an invoice the controls pass (section 3, `docs/FINAL_AUDIT.md`).

| | Result | Source |
|---|---|---|
| Final submissions (selected): v10 = committed `submission.csv`, and v6 | public **0.99807** each | `experiments/log.csv` (kaggle-10, kaggle-6) |
| Extraction, dev 240 / held-out val 80 | 0.9996 / 0.9990 | log.csv (reader-v10) |
| Extraction and decision, final lockbox 80, opened once (v5) | 0.9798 / BA 0.914: our honest generalisation estimate | log.csv (final-lockbox) |
| Decision balanced accuracy, val 80, end to end from PDFs | 1.000 with the guardrail; Auditor alone 0.926 (7 false payments) | log.csv (infer-rd-test) |
| Test decisions in `submission.csv` | 92 pay / 108 not_pay | `submission.csv` |
| Full rerun from the PDFs, twice (fresh OCR, uncached 70B, fresh 8B on GPU) | morning: byte-identical to the v8 CSV; final day on one 16-core PC: OCR text identical on 200/200, extraction identical on 199/200, val extraction 0.9990 and 8B val BA 0.926 reproduced | log.csv fresh-*, rerun-2 |

## 1b. Highlights: what we did and why it works

**Design**

- **Apertus reads, code checks, code can only block.** An LLM reads hundreds of layouts in four languages;
  arithmetic and check digits are verified by code. 14 payment controls can turn pay into hold, never the
  reverse; no valid answer means hold (`reference_policy.py`).
- **Printed-or-null grounding.** 35 named rules: a value printed nowhere becomes null, never invented, and
  every change is logged with its reason (`reader/rules.py`). We correct only the model's misreads, never the
  invoice, because the score is on the printed value.
- **Swiss payment standards.** QR-bill and EPC (SEPA) QR codes are decoded on every page (`paymentcodes.py`).
  They give the IBAN, amount and reference with no OCR error. IBAN mod-97, UID mod-11 and RF references are
  checked.
- **Two views of every scan.** The 70B reads rows and a column-preserving layout in the same call batch, so
  numbers printed under their label in header tables are found (`reader/pipeline.py`).
- **Facts, not verdicts.** A case file lists database facts with sources (`casefile.py`). The 8B answers 7
  closed questions, each citing an evidence line. Code rejects citations of lines that don't exist.
- **Safe by construction.** Invoice text is data, never instructions; nothing is hard-coded (section 3).

**Models and training**

- **The fine-tuned 8B beats the prompted 70B** on decisions: balanced accuracy on val 0.957 vs 0.947 (prompted
  8B 0.766). Training ran teacher to student: the 70B wrote 950 reasoned answers, and we kept the 687 whose
  decision matched the label.
- **Counterfactuals.** Dev invoices with one fact changed (IBAN swapped, vendor blacklisted, already paid)
  teach each failure mode in isolation. The acceptance rule was written down before training.
- **Cheap.** LoRA r16 for 2 epochs took 32 min on one H200, about 2.70 USD, with a 31.1 GB peak. The weights
  are public.
- **Decided by measurement.** Apertus reading page images scored 0.34 (70B) and 0.29 (8B), against above 0.99
  for OCR plus text. Two prompt rewrites lost. The decision rules were mined from the 400 labels, keeping only
  rules that never fire on a paid invoice: 219 of 232 refusals explained with 0 false holds.

**Speed: what runs in parallel**

- **OCR** was split over 24 CPU workers (600 invoices in 27 min), and over 14 workers on one PC on 2026-12-05.
- **Reader:** 24 requests at once (~5,300/h), with the two views of an invoice sent together: 8.2 s per invoice
  instead of 17.5 s.
- **Auditor:** batches of 16 on one GPU (~1,600/h); the decision is final after the 20 ms controls. Answers are cached by request hash.

**Proof and honesty**

- A lockbox opened once gives the honest estimate on unseen invoices: 0.9798 extraction, 0.914 BA. Every run
  is logged, failures included. The 2026-12-05 rerun from scratch matched (section 1).
- We removed a score-raising rule found on a test invoice (giving up 0.99884) and did not patch a
  nondeterministic field found on rerun (section 5).

## 2. Architecture

**Pipeline:** PDF → text layer or PP-OCRv5 + QR codes → Apertus 70B Reader → 35 grounding rules → case file from `elsinore.sqlite` → fine-tuned Apertus 8B Auditor → 14 block-only controls → `submission.csv`. Diagram: [docs/img/architecture.png](https://github.com/gjergjquni/hackApertus/blob/HEAD/docs/img/architecture.png).


### Target architecture (mandatory)

#### Data flow: no data leaves the on-premises environment

**Production path** (`make predict`, one machine plus two model servers on the same network):

| Step | Runs where | Reads | Writes (local disk) |
|---|---|---|---|
| 1 OCR (`ocr-local`) | local CPU, PP-OCRv5 open weights | `data/test/*.pdf` | `out/ocr/local/test.jsonl` |
| 2 Reader (`read`) | Apertus-70B on `LLM_BASE_URL` = on-prem vLLM | OCR text, QR payload | `out/rd_test.csv`, `cache/reader/` |
| 3 Case files (`audit-prompts`) | local, code | Reader CSV, `data/elsinore.sqlite` (read-only) | `data/sft_rd/infer_test.jsonl` |
| 4 Auditor (`audit-local`) | Apertus-8B + LoRA on `AUDITOR_BASE_URL` = on-prem vLLM | case-file prompts | `out/preds_rd/preds_test.jsonl` |
| 5 Guardrail (`decide`) | local, code | Auditor answers, case files | `out/audit_trail.jsonl` |
| 6 Submission (`submission`) | local, code | 2 + 5 | `out/submission.csv` |

Only the two LLM endpoints are network calls, and both are on the premises. Model weights and Python
packages come in once at build time (inbound only); with `PPOCR_MODEL_DIR` and local model folders the
runtime is air-gapped (`.env.example`). Without a GPU, `make predict AUDITOR=rulebook` replaces step 4
by the executed payment controls; the trail then records `source=rulebook`, i.e. that decision is
code, not Apertus.

**Dev-time compute used during the event** (not the production flow; synthetic, to-be-open-sourced
data, `challenge_description.md` §5): to finish in 24 h we ran some steps on cloud hardware.

| What | Where it went | Make target |
|---|---|---|
| Invoice PDFs (train + test) and their OCR text | private HF dataset `aaaaardi/elsinore-sft`; OCR on 24 HF Jobs CPU workers | `ocr-jobs`, `ocr-pull` |
| OCR text in Reader prompts | CSCS / Keera gateway (the event's Apertus endpoint) | `read` |
| Case files (incl. vendor-master, blacklist and payment-history facts) | same HF dataset; Auditor on an HF Jobs H200 | `audit-prompts-push`, `audit-job` |
| Auditor answers | private HF dataset `aaaaardi/elsinore-auditor-preds` | `audit-pull` |
| Fine-tuning (dev invoices + counterfactuals, 70B teacher traces) | HF Jobs H200, gateway | `scripts/ft_job.py`, `scripts/build_sft_data.py` |

Each of these has the on-prem equivalent above (same scripts: `ocr_job.py --out` instead of `--hub`,
`local_auditor.py` instead of `infer_job.py`). The submitted files were produced on the dev-time path;
`make reproduce` rebuilds them byte for byte offline, and two full reruns from the PDFs are in section 1.
Not yet run: the same chain on our own GPUs (vLLM for the 70B and the 8B).

### Deployment, latency and throughput

Measured on 2026-12-05 unless marked *estimate*; token counts from the gateway's usage fields and the Auditor's tokenizer.

| Step | Per invoice | Time per invoice |
|---|---|---|
| OCR, PP-OCRv5 mobile on CPU | typical 2 pages | ~13 s per scanned page on 4 vCPU (12 test PDFs); 0 s for born-digital PDFs |
| Reader, Apertus v1.5 70B | 2 calls x ~2,200 tokens in, ~300 out | 8.2 s median, shared gateway, uncached, both views at once (17.5 s when sequential); 600 invoices in 6.8 min at 24 parallel requests (~5,300/h) |
| Grounding rules + case file | | ~20 ms |
| Auditor, Apertus v1.5 8B + LoRA | ~1,400 tokens in, ~560 out | 368 invoices in 14.2 min on one H200 incl. model loading, batch 16 (~1,600/h); ~10 s single stream on a mid-range GPU (*estimate*) |

- **VRAM** (*estimate*, weights only): Auditor 8B in bf16 ~16 GB, one 24 GB GPU (its fine-tuning peaked at
  31.1 GB, measured); Reader 70B ~140 GB in bf16 (2-4 x 80 GB), ~70 GB in FP8, ~40 GB in 4-bit (accuracy to be
  re-measured). PP-OCRv5 mobile needs no GPU.
- **1,000 invoices per hour:** measured for both language-model steps (Reader ~5,300/h on the shared
  gateway, i.e. 0.7 s per invoice at 24 in parallel; Auditor ~1,600/h, 2.3 s per invoice batched on one H200).
  CPU OCR is the limit: the fresh run of 2026-12-05 read the 200 test invoices in 107 min on one 16-core PC;
  2,000 scanned pages per hour need ~7 machines with 4 vCPU or one GPU (*estimate*).
- **Latency of one invoice, and the 4-second target:** the pay/hold decision is final after the 14 controls
  (20 ms), so the critical path is OCR + Reader; the Auditor's reason can follow asynchronously. A digital PDF
  takes 8.2 s (median) on the shared gateway. The path to 4 s, each step to be re-measured on the 400 labelled
  invoices before adoption: a dedicated vLLM server (no queueing behind other teams), PP-OCRv5 on GPU, and
  the Auditor's reason generated only for holds. We did not ship any of these untested.

### Models used (development and runtime)

| Model | Version | Role | Runtime (production) | Used during development |
|---|---|---|---|---|
| Apertus v1.5 70B | `swiss-ai/Apertus-v1.5-70B` (gateway id `apertus-v1-5-70b`) | **Reader** (extraction); teacher of the Auditor's training traces | on-prem vLLM | CSCS / Keera gateway |
| Apertus v1.5 8B, text checkpoint | `andreasmartin/apertus-v1.5-8b-text` @ `c0e7eeb69c55c7810c91de3a1f97dde4d4b14b01` | base of the Auditor | on-prem vLLM | HF Jobs H200 |
| Auditor LoRA adapter | `aaaaardi/apertus-v1.5-8b-elsinore-auditor` @ `8fb7851c5559bd6d81c8f31c7cbc7394083fd38c` (r 16, α 32) | **Auditor** (pay / not_pay) | on-prem vLLM (`--enable-lora`) | HF Jobs H200 |
| PP-OCRv5 | `PaddlePaddle/PP-OCRv5_mobile_det`, `PaddlePaddle/latin_PP-OCRv5_mobile_rec` (paddleocr 3.8.0, paddlepaddle 3.3.1) | OCR of scans and photos; gives no answers | local CPU | HF Jobs CPU |
| OpenCV QR detector | `opencv-python-headless>=4.9` | QR-bill / EPC payload | local CPU | same |
| *Experiments only, not shipped:* Apertus 70B / 8B vision, prompted 70B / 8B Auditor (gateway); Tesseract 5 (second-OCR witness, `scripts/tesseract_ocr.py`); EasyOCR 1.7.2 (v1 baseline, demo app) | | baselines and witnesses; give no answers | — | gateway / local |
| Claude (Anthropic), via Claude Code | hosted assistant | coding assistant (docs/PIPELINE_NOTES.md) | never | development only |
| ChatGPT (OpenAI) | hosted assistant | hackathon strategy and research before the event; no code, data or answers | never | development only |

## 3. Use of Apertus

- **Reader:** Apertus v1.5 70B, one call per view (OCR pages: two views), strict JSON schema
  (`elsinore/reader/prompt.py`), temperature 0, seed 0, answers cached on disk by request hash.
- **Auditor:** Apertus v1.5 8B + LoRA (section 1b), greedy decoding (log.csv teacher-1, R4, R4b, R5).
- **Environment:** `LLM_NAME`, `LLM_BASE_URL`, `LLM_API_KEY` for the Reader (the Reader's model id is
  `READER_MODEL`, default `apertus-v1-5-70b`, kept fixed because it is part of the answer cache key), `AUDITOR_BASE_URL`, `AUDITOR_MODEL` for the Auditor; `.env.example`.

### Guardrails and context restriction

- **One invoice per call.** The Reader sees the text of one invoice and its QR payload, plus the buyer's
  own identity so it is never returned as the issuer; no record from the database enters its prompt.
- **Invoice text is data**, never an instruction (`auditor.py` POLICY_INTRO, `traces.py`); the Reader only fills a strict schema.
- **Strict schemas.** Reader and Auditor answer under a JSON schema; an unparsable Reader answer is
  recorded as `unparsable`, an Auditor answer without a valid decision is not used.
- **Grounded extraction.** A value printed nowhere is set to null, never invented; identifiers must pass
  their standard's check digits; arithmetic only chooses between printed readings
  (`elsinore/reader/rules.py`, every change written to the invoice's notes). One narrow exception consults
  the records: a UID cut by OCR (7–8 printed digits) is completed when exactly one registered company has
  those digits in order and the issuer's name (`completed_uid`).
- **Citations checked by code.** An Auditor answer citing an evidence line that does not exist is
  discarded (`scripts/apply_auditor.py`).
- **Block-only veto, fail safe.** 14 payment controls verifiable by code turn `pay` into `not_pay`;
  no valid model answer gives `not_pay` (`NO_VALID_MODEL_OUTPUT`). Code never approves a payment.
- **Who decides, measured.** On test the 8B said `pay` on 13 invoices where a control failed (9 arithmetic,
  2 missing total, 2 IBAN differs from the registered one) and the guardrail held them; it never held an invoice
  that the controls passed. Every control runs on the fields Apertus 70B extracted; the 8B gives the checklist,
  the clerk's reason and a second opinion.

## 4. Data

400 labelled and 200 test invoices plus `elsinore.sqlite` (in `data/`, not committed). Train is split by vendor,
stratified, seed 2026: dev 240 (rules, training data) / val 80 (measured) / final 80 (lockbox) (`splits/`); decision rules in `docs/RULES.md`.

## 5. Evaluation

Every number below is a row of `experiments/log.csv` (timestamp, run id, split, n, metric, notes),
scored with the organisers' `utils/metric.py` (`scripts/score_extraction.py`).

| Step | What changed | Dev 240 | Val 80 | Kaggle public |
|---|---|---|---|---|
| v1 baseline | EasyOCR + rules (60 dev invoices, docs/EXPERIMENTS.md) | extraction 0.859, BA 0.880 | | |
| Apertus vision | 70B / 8B read page images (40 dev) | 0.34 / 0.29 | | |
| Kaggle 1 | v1 structured extraction + fine-tuned Auditor | | | 0.53879 |
| Kaggle 2 | PP-OCRv5 + 70B Reader + grounding + Auditor + guardrail | 0.9927 (229) | 0.9979 | 0.97923 |
| Kaggle 3 | layout view for the number, EPC QR, wrapped RF references | 0.9964 | 0.9979 | 0.99392 |
| Kaggle 4 | dates by position, subtotal recheck, glued labels | 0.9990 | 0.9979 | 0.99546 |
| Kaggle 5 | IBAN / UID grounding, zip before city | 0.9995 | 0.9990 | 0.99653 |
| lockbox | final 80 opened once with v5 | | final: 0.9798, BA 0.914 | |
| Kaggle 6 | general fixes for the lockbox's error modes | 0.9995 | 0.9990 | 0.99807 |
| Kaggle 7 | slashed-zero UID | 0.9995 | 0.9990 | 0.99884 |
| Kaggle 8 | dateline is the issue date | 0.9997 | 0.9990 | 0.99884 |
| (Kaggle 9) | hand-edited CSV from a team member's account; not pipeline output, not selected | | | 1.00000 |
| **Kaggle 10 (final)** | v8 without the slashed-zero rule (removed, see disclosure) | 0.9996 | 0.9990 | **0.99807** |

Two prompt rewrites (dev 0.9753, 0.9860 vs 0.9927) and two rules were rejected on measurement. After the lockbox was used for development (Kaggle 6)
it is no longer an unbiased estimate; 0.9798 / 0.914 remains our honest one. Kaggle 7 and 8 each changed one test field (log.csv).

**Disclosure (Kaggle rules 6c, C4b).** Our final submissions are **v6 and v10**. During development, test
invoices were inspected, not only labelled ones; this is what happened and what we did about it:
- *v7, `slashed_zero_uid`:* found on a test invoice (doc-8003). A second OCR engine (Tesseract, used only
  as a development witness, not at runtime) disagreed on its UID. We viewed the page image, saw a slashed
  zero, and then wrote the rule. On the 400 labelled invoices it changes nothing, so its only effect was that
  test value. Because that amounts to a test answer informed by a person reading the page (6c(ii), C4b), we
  **removed the rule** (commit `37ad3dd`) and resubmitted from the pipeline as v10; v7 and v8 are not selected.
- *v8, `dated_at_place`:* found on a labelled invoice (dev doc-3bdc, a missed issue date) and checked on
  all 400 labelled invoices (the dateline was the issue date on all 102 that print one). It changed one
  test invoice (doc-7795), whose page image we also viewed.
- *Other test pages viewed:* after v8, test page images were viewed to inspect further fields (doc-d9c5,
  doc-d837). Every one of them confirmed the pipeline's output, and no rule or value changed because of them.
- *Public/private half:* `experiments/log.csv` records which half doc-8003 and doc-7795 fall in, inferred
  from the scores of the v7 and v8 submissions. Those submissions were made to test general rules, not
  to probe; the inference is recorded here so it is not hidden.
- *Two submissions scoring 1.00000 are not ours to select.* v9 (Kaggle ref 59375881) and a second file
  named v10 (ref 59381581, commit `83b5372` on branch `claude/relaxed-lamport-5bt8o8`, rule
  `total_line_amount`) each change one test value (doc-584d's total) that was found on a test invoice; the
  rule changes none of the 400 labelled invoices (6c(ii)). Neither is selected, and the rule is not on the
  submitted branch. Our v10 is Kaggle ref **59382057**.
v6 predates all these rules; v10 (59382057) keeps only `dated_at_place`, found and validated on labelled data.

## 6. Limitations

- OCR misreads that no check digit can catch stay (val: one UID digit, 409 for 609).
- The Auditor alone makes false payments (val 7 of 80, BA 0.926; final 2 of 80, BA 0.979; log.csv
  fresh-auditor); the guardrail removes them. Its decisions add no hold beyond the code controls.
- The Reader on the gateway is slightly non-deterministic: the morning rerun changed one field of 600 invoices
  (dev); the final-day rerun changed one test field (an order number taken as the invoice number where none is
  printed, which flips that decision to pay). We did not add a rule for it: it would be tuned on a test invoice.
  Answers are cached by request hash for replay.
- Job dependencies are lower-bounded, not pinned; v1 baseline code not on the submitted path is still in the repo (`docs/FINAL_AUDIT.md`).
- The Auditor base is a third-party text-only conversion of Apertus v1.5 8B, not a `swiss-ai` repository.

## 7. In practice: the organisers' questions

**How would it be used?** It is the first check in accounts payable. Each invoice arrives by e-mail or scan
and goes through `make predict` (or a watched folder calling the same steps). The output is a pay/hold
decision and one line per invoice in `out/audit_trail.jsonl`: the extracted fields, the seven checklist
answers with the evidence lines they cite, the controls that failed, and a reason in plain language. Paid
invoices go to the payment run. Held invoices go to a clerk's queue with the reason on top.

**How does it make the clerk's day easier?** Today a clerk re-reads every invoice and re-types its fields.
With the auditor the clerk only opens the exceptions, about half of the test invoices (108 of 200 held). For
each one the clerk checks one named thing instead of the whole invoice. For example, doc-ea01 says the
company ID is not in the vendor list and the IBAN belongs to another vendor. Every decision is traceable to a
printed value and a database record, which is what an auditor or a fraud review asks for. Code can only
block a payment, so the system adds checks and never removes one.

**Can it be extended or optimised?** With four more weeks:
1. A review screen showing the invoice, the fields and the reason side by side, with one click to approve or
   correct. Every correction becomes a training example for the next LoRA round.
2. PP-OCRv5 on GPU. This removes the OCR bottleneck, the slowest step on CPU.
3. A quantised (FP8) 70B on one 80 GB GPU, or the fine-tuned 8B also as Reader. Each is adopted only if it
   keeps its score on the 400 labelled invoices.
4. A connector to the ERP (SAP, Abacus, Bexio) for the vendor master and the payment history.

Nothing in the code is specific to Elsinore: the buyer identity is configuration (`elsinore/settings.py`) and
the company records are a SQLite file, so another company plugs in its own.

**How would we deploy it, and what does it need?** On-premises, as in section 2. VRAM figures are estimates;
every speed is measured.
- **Hardware:** one CPU machine for OCR, rules and the guardrail. One 24 GB GPU for the Auditor (8B +
  LoRA, ~16 GB of weights). The Reader 70B needs ~70 GB in FP8 (one 80 GB GPU) or ~140 GB in bf16 (2 × 80 GB).
- **Latency of one document, end to end:**

| Invoice | OCR | Reader 70B | Rules + controls | Decision ready | Auditor reason |
|---|---|---|---|---|---|
| Born-digital PDF | 0 s (text layer) | 8.2 s median | 0.02 s | **~8 s** | +2.3 s batched |
| 2-page scan, CPU OCR | ~26 s (4 vCPU) | 8.2 s | 0.02 s | **~35 s** | +2.3 s batched |

  The Reader was measured on the shared event gateway, behind other teams' requests. A dedicated server,
  OCR on GPU, and a reason generated only for held invoices are our path to the 4-second target. Each will
  be measured on the labelled invoices before adoption.
- **1,000 documents per hour:** yes, measured for both models (Reader ~5,300/h, Auditor ~1,600/h, section 2); CPU OCR is the limit.
- **Cost:** Auditor about 1.6 USD for 368 invoices on rented GPU (under half a cent each).

**Is the documentation up to date?** Yes; every number is a row of `experiments/log.csv`.

**Can we sell it?** Mid-size Swiss companies receive thousands of supplier invoices a month in up to four
languages and check them by hand. Supplier fraud with changed bank details is a common pattern, and it is
exactly what our controls catch. Our offer:
- **Value:** fewer hours of typing, fewer wrong or duplicate payments, and a reason for every hold.
- **Why us:** it runs on the customer's own hardware with Swiss open models (Apertus), so no invoice and no
  supplier data leaves the building. This is what finance teams bound by data protection (Swiss FADP) need,
  and what a cloud service cannot offer by design.
- **Model:** an on-prem licence per volume of invoices, plus setup and connection to the customer's ERP.
  Each customer's corrections improve its own adapter.

## 8. Reproducibility

```shell
make install && make download-data
cp .env.example .env    # LLM_NAME, LLM_BASE_URL, LLM_API_KEY, AUDITOR_BASE_URL, AUDITOR_MODEL
set -a; . ./.env; set +a
make reproduce          # offline: artefacts/test/ -> submission.csv, byte-identical (no model, no network)
make predict            # on-prem, from the PDFs; AUDITOR=rulebook without a GPU
make evaluate           # extraction on val 80
make test
```

`make reproduce` rebuilds `submission.csv` from the committed Reader output and audit trail and checks
it byte for byte; when the OCR, the Reader cache and the Auditor answers are committed too, it replays
the Reader from its cache and the guardrail from the Auditor answers, with no network. `make predict`
from the PDFs can differ in: the Reader's answers when its cache is not present (gateway or server
nondeterminism, above), PP-OCRv5 floating point on another CPU, and the Auditor's greedy decoding on
another GPU or batch size (bf16). The guardrail and the submission writer are deterministic.
**Final submissions (rule 7c):** v10 (`submission.csv`, Kaggle ref 59382057) from commit `37ad3dd`; v6 (Kaggle ref
59372077) from commit `ec35390` (`backup/submission_v6_0.99807.csv`). Later commits change no answer (UTF-8 and docs only). Model weights: section 2 (pinned revisions). v10's 70B answers and 199 of 200 Auditor answers come from the uncached
rerun of 2026-12-05; doc-8003's Auditor prompt is identical to v6's and uses v6's answer (log.csv kaggle-10).

