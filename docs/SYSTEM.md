# ELSINORE invoice auditor: how the system works

*To pay, or not to pay.* For every incoming vendor invoice (a PDF: born-digital, scanned or
photographed; German, French, Italian or English), the system extracts the invoice's fields
and decides `pay` or `not_pay`. **Apertus gives the answers.** Code supplies facts and can only
block a payment, never approve one.

| | Result |
|---|---|
| Kaggle public leaderboard | **0.97923** (was 0.53879 before this architecture) |
| Extraction accuracy, held-out val (80 invoices) | **0.998** |
| Extraction accuracy, dev (240 invoices) | 0.993 |
| Pay / not_pay balanced accuracy, val, end-to-end from PDFs | **1.000** |
| Same, dev | 0.982 |
| Time per invoice | about 40 s (OCR ~30 s on one CPU core, Reader ~7 s, Auditor ~4 s) |
| Cost per 200 invoices | about 1.8 USD (OCR 0.20 + Auditor GPU 1.60; the Reader runs on the provided gateway) |

---

## 1. The task and how it is scored

* **Input:** 200 test invoices (PDF), plus the buyer's company records `elsinore.sqlite`. The records
  hold `vendors` (UID, name, IBAN, address), `blacklist` and `paid_invoices`.
* **Output per invoice:** the extraction (number, dates, currency, issuer name/address/UID,
  subtotal, total, IBAN, payment reference) and the disposition `pay` / `not_pay`.
* **Score** = weighted field accuracy × balanced accuracy of the dispositions.
  * Weight 3: IBAN, total, currency, reference, issuer name, number.
  * Weight 2: due date, UID, address.
  * Weight 1: issue date, subtotal.

  A wrong decision costs more than a wrong field.
* **Training data:** 400 labelled invoices (`train.csv`: gold extraction and the clerk's decision; 168 pay,
  232 not_pay).

### What the labels taught us (found on train, documented in `docs/RULES.md`)
* **Values are as printed, faults included.** Printed typos are kept ("Zürch", "SSarnen"), printed wrong
  amounts are kept, and an invalid printed IBAN or UID is kept. These faults are exactly the reasons to refuse.
* **The clerk refuses when** any of the following holds (the rules 1–9 in `docs/RULES.md`; none of rules 1–8
  ever fires on a paid invoice):
  * a mandatory field is missing: number, total, UID or IBAN;
  * a check digit fails;
  * the vendor is unknown;
  * the IBAN differs from the registered one or belongs to another vendor;
  * the vendor is blacklisted;
  * the invoice was already paid;
  * the total is inflated;
  * the VAT does not add up.
* **Not reasons to refuse** (they occur on paid invoices): a name typo, a different address, a
  missing payment reference, EUR from a Swiss vendor, 0% VAT.

---

## 2. Architecture

```mermaid
flowchart LR
  PDF[Invoice PDF] --> P{Text layer?}
  P -- yes --> T[PDF text]
  P -- no --> O[PP-OCRv5<br/>lines + boxes]
  PDF --> Q[QR-bill decode<br/>OpenCV]
  T --> R[Apertus-70B Reader<br/>strict JSON schema]
  O --> R
  Q --> R
  R --> G[Grounding rules<br/>code, 21 rules]
  G --> E[Extraction<br/>to Kaggle]
  G --> C[Case file<br/>facts A–F from records]
  C --> A[Fine-tuned Apertus-8B<br/>Auditor]
  A --> V[Guardrail<br/>14 payment controls,<br/>can only block]
  V --> D[pay / not_pay]
```

Each box is one module with one job:

| Stage | What it does | Code |
|---|---|---|
| Perception | Text of every page: the PDF text layer if the page has one (>200 chars), else PP-OCRv5 OCR at 300 dpi; QR codes decoded on every page | `scripts/ocr_job.py` |
| Text | OCR boxes regrouped into visual rows (top→bottom, left→right); QR payload parsed by the SIX spec | `elsinore/reader/text.py` |
| Reader | Apertus-70B reads the text + QR payload and fills a strict JSON schema | `elsinore/reader/prompt.py`, `pipeline.py` |
| Grounding | Code checks every value against what is printed and against the standards | `elsinore/reader/rules.py` |
| Case file | Facts with sources: printed values, check digits, vendor master, blacklist, payment history, VAT arithmetic | `elsinore/casefile.py`, `tools.py` |
| Auditor | Fine-tuned Apertus-8B answers a 7-question checklist, citing evidence lines, then decides | `elsinore/auditor.py`, `traces.py`, `scripts/infer_job.py` |
| Guardrail | A `pay` becomes `not_pay` if any payment control fails; code never turns `not_pay` into `pay` | `elsinore/reference_policy.py`, `scripts/apply_auditor.py` |
| Submission | Written and read back with the organisers' own reader | `scripts/make_submission.py` |

---

## 3. Stage by stage

### 3.1 Perception: why OCR, and why PP-OCRv5
The first submission (0.539) read the page **images** with Apertus vision through the gateway. On 40
dev invoices that scored 0.34 extraction accuracy (70B) and 0.29 (8B). The gateway resizes every page
to a fixed image budget, and digits on scans and phone photos get misread. **OCR was the bottleneck,
not the language model.** 182 of the 200 test invoices are scans or photos.

PP-OCRv5 is an open-weights OCR model from PaddlePaddle (Apache-2.0):
* detector `PP-OCRv5_mobile_det` + recogniser `latin_PP-OCRv5_mobile_rec`;
* it reads these pages almost exactly;
* it runs on CPU as 24 parallel Hugging Face Jobs, about 15 min for all 600 PDFs.

Born-digital pages skip OCR and use the exact PDF text layer. Swiss QR-bills are decoded with OpenCV;
their payload is machine-exact for the IBAN, reference, amount and currency.

### 3.2 Reader: Apertus-70B
* **Input:** the QR-bill payload (when decoded), then the text of every page.
* **Output:** a strict JSON schema (the competition fields + `vat_amount`, `vat_rate`, `vat_rows`).
* **Settings:** temperature 0, seed 0, disk-cached, so reruns replay identical answers.
* **Prompt** (`prompt.py`, version `v2`): the team's extraction prompt plus the Reader's rules.
  * We tried to clean it up and measured each version on dev. A contradiction-free rewrite scored 0.975,
    and v2 with only its contradictory lines removed scored 0.986, against v2's 0.993. The rewrite made the
    model return the buyer as the issuer more often.
  * So v2 stays, and its two inconsistent lines are documented in the code.
  * An uncached rerun of v2 gave the same score, though only 205 of 229 raw answers were identical. The
    grounding rules absorb the model's small run-to-run variation.

### 3.3 Grounding rules: the heart of the reliability
Three principles, applied field by field (`rules.py`; every change is written to the invoice's
`notes`, so each extraction carries its own audit trail):

1. **Grounded.** A value must be printed in the text or the QR payload. A value printed nowhere is
   replaced by a printed candidate or set to null; it is never invented.
2. **Standards first.** Every identifier must pass its standard's check:
   * IBAN: ISO 13616 mod-97;
   * Swiss UID: CHE mod-11;
   * QR reference: mod-10;
   * RF reference: ISO 11649.

   OCR look-alikes (O/0, l/1, S/5, B/8, g/9) are undone only where the standard requires a digit.
3. **As printed, faults included.** Arithmetic only chooses between printed readings; it never
   computes a value that is not printed.

| Rule | What it does | Example |
|---|---|---|
| `iban_from_qr` | QR IBAN wins over a read IBAN that fails mod-97 | |
| `structured_reference` | reference must be a QR/RF reference with valid check digits; else QR's, else null | "Fattura 2025-0001" → null |
| `swiss_uid` | UID = a printed CHE number, never the buyer's own; a foreign VAT number is not it | |
| `vat_summary` | VAT rows kept only if their bases add up to the subtotal (else they are line items) | |
| `subtotal_from_bases`, `skipped_vat_base` | net amount from the VAT bases when the reading was one rate's base and the sum closes | |
| `date_order` | a due date never precedes the issue date | |
| `printed_iban` | an OCR-misread IBAN is replaced by a printed one that passes mod-97 and is ≥80% similar | `CH93 OO76…` → `CH9300…` |
| `due_from_term`, `house_number` | due date from "30 Tage", house number after the street, only if missing | |
| `labelled_subtotal` | subtotal = the one amount printed next to a net label (DE/FR/IT/EN lexicon) | "Imponibile 6'804.-" |
| `vat_column_slip` | the amount read as subtotal is exactly rate × a printed "VAT 8.1% on X": the column slipped a row, X is the subtotal | 2'523.77 = 8.1% × 31'157.63 |
| `printed_total` | a total printed nowhere (and not the QR amount) → null | |
| `total_not_the_subtotal` | a total equal to the subtotal must itself be printed on a total line or be the QR amount | invoice printing only "Imponibile 12'735" → total null |
| `reconciled_vat` | if the VAT rows don't reconcile, the unique set of printed (base, VAT) pairs with VAT = rate × base and bases + VAT = total | a deliberately wrong VAT reconciles with nothing and stays a finding |
| `completed_uid` | a UID cut by OCR (8 of 9 digits) is completed from the records only if exactly one company has those digits in order and the issuer's name | `CHE-89187.193` → `CHE-891.847.193` |
| `reference_in_text`, `number_after_label` | reference / invoice number printed after its label, when the model returned none | "Beleg-Nr. 2026-0001" |
| `printed_currency` | the currency the amounts are printed in, when only one is | |
| `city_as_printed` | the spellings after the postcode vote: a printed typo repeats, an OCR misread does not | "Zürch" ×3 kept, "Locamo" ×1 rejected |

All language-dependent words are in **one file**, `lexicon.py`. All tolerances are in `amounts.py`:

| Constant | Value | Meaning |
|---|---|---|
| `SAME_AMOUNT` | 0.005 | two readings of one printed amount |
| `ROUNDED_VAT` | 0.011 | VAT = rate × base, rounded to the cent |
| `SUMS_CLOSE` | 0.02 | subtotal + VAT = total |

### 3.4 Case file
From the grounded extraction, code builds facts with their sources, grouped A–F:
* A: printed values;
* B: check digits;
* C: vendor master (UID found? registered IBAN equal? IBAN registered to other vendors? similar names);
* D: blacklist hits;
* E: payment history (same number already paid, also ignoring punctuation);
* F: exact VAT arithmetic.

The facts are rendered as numbered evidence lines E1…En. No verdicts.

### 3.5 Auditor: fine-tuned Apertus-8B
* **Task:** answer seven closed questions about the case file, then decide:
  1. Complete?
  2. Identifiers valid?
  3. Known vendor?
  4. Not blacklisted?
  5. Bank details trusted?
  6. Not already paid?
  7. Amounts add up?

  For each question it first cites evidence lines, then reasons, then answers. The schema forces that
  order. Then it gives `z1_decision` and a short reason for the clerk. Citations are checked by code.
* **Model:**
  * base `andreasmartin/apertus-v1.5-8b-text` at revision `c0e7eeb6…` (a text-only checkpoint of Apertus-v1.5-8B);
  * LoRA adapter `aaaaardi/apertus-v1.5-8b-elsinore-auditor` at revision `8fb7851c…`.
* **Training:**
  * LoRA r=16, α=32, dropout 0.05, on q/k/v/o/up/down projections (0.49% of the weights);
  * learning rate 2e-4, 2 epochs, effective batch 16, max length 3072;
  * one H200 HF Job, 32 min, about 2.70 USD.
* **Training data** (`scripts/build_sft_data.py`): **only dev invoices**, plus *counterfactuals*.
  * A counterfactual changes one printed fact on a copy of a real invoice, and the whole case file is
    recomputed.
  * About half the mutations are deliberately irrelevant (name typo, no reference, other address), so the
    model cannot learn "anything changed means not_pay".
  * Apertus-70B wrote the reasoning traces as teacher. A trace was kept only if its decision matched the
    label: 950 generated, 687 kept.
* **Measured on val** with gold extractions: balanced accuracy 0.957, against 0.947 for the prompted 70B and
  0.766 for the prompted 8B. On the real Reader output: 0.926 alone, with 7 false payments and 0 false holds.

### 3.6 Guardrail
A `pay` becomes `not_pay` if any of 14 controls that code can verify fails (`CONTROL_VETO`):
* a mandatory field is missing: number, total, issuer UID or IBAN;
* a check digit fails: IBAN or UID;
* the vendor is unknown, the IBAN differs from the registered one, or the IBAN belongs to another vendor;
* the vendor is blacklisted, or the invoice was already paid;
* the total is inflated, the VAT does not add up, or a VAT amount is wrong.

Code never approves. On val it removed all 7 false payments and added no false hold, for a final balanced
accuracy of 1.000. On test the Auditor and the controls agree on all 200 invoices (91 pay, 109 not_pay;
54.5% held, against 58% on train).

---

## 4. Models used (all must be listed in the report)

| Model | Role | Where it runs |
|---|---|---|
| PP-OCRv5 (`PP-OCRv5_mobile_det`, `latin_PP-OCRv5_mobile_rec`), PaddlePaddle, Apache-2.0 | OCR of scanned/photographed pages (perception only; gives no answers) | HF Jobs, CPU (`cpu-upgrade`) |
| Apertus-v1.5-70B (`apertus-v1-5-70b`) | **Reader** (extraction); teacher of the Auditor's training traces | competition gateway |
| Apertus-v1.5-8B, text checkpoint `andreasmartin/apertus-v1.5-8b-text@c0e7eeb6…` + LoRA `aaaaardi/apertus-v1.5-8b-elsinore-auditor@8fb7851c…` | **Auditor** (pay / not_pay) | HF Jobs, H200 GPU |
| *Experiments only:* Apertus vision through the gateway (70B, 8B); prompted 8B and 70B auditors | baselines, not shipped | gateway |

## 5. Data

| Data | Where | Use |
|---|---|---|
| 400 train PDFs + `train.csv` (gold extraction and decision) | Kaggle → `data/` | development and measurement |
| 200 test PDFs, `submission.csv` (ids) | Kaggle → `data/` | the submission |
| `elsinore.sqlite` (vendors, blacklist, paid_invoices) | Kaggle → `data/` | case-file lookups, UID completion |
| Splits of train: **dev 240 / val 80 / final 80** | `splits/` | dev: build rules + training data. val: measure. final: a lockbox, never opened |
| Auditor training data: 687 traces (dev + counterfactuals), val 80 | `data/sft/` | fine-tune |
| Private HF dataset `aaaaardi/elsinore-sft` | Hub | PDFs, OCR shards (`ocr/ppocrv5/`), training data, job scripts |
| Private HF dataset `aaaaardi/elsinore-auditor-preds` | Hub | Auditor outputs per run |

## 6. How we avoided overfitting
* **Rules were built on dev only.** Val was measured, never looked at for designing, with one exception
  that is logged: the "VAT column slip" was spotted on val errors, then confirmed on dev, where it fires
  once, correctly.
* **The final 80 invoices are still sealed**, for one last check.
* **Every rule is a general principle** (grounding, a standard, printed-as-is), never an invoice-specific
  patch. There are no vendor names, ids or amounts in the code.
* **Rules that looked good but measured badly were dropped.** Example: requiring every total to sit on a
  total line would have wrongly removed 17 of 235 dev totals. Only the narrow, safe form shipped.
* **The test set was never used to tune anything.**
* **Every experiment, including the failures, is in `experiments/log.csv`.**

## 7. Measurements that shaped the system

| Experiment | Set | Result |
|---|---|---|
| Apertus vision 70B / 8B reading page images | dev 40 | 0.34 / 0.29 extraction → OCR is the bottleneck |
| Team baseline (Tesseract + rules + Apertus) | dev 60 | 0.86 extraction |
| PP-OCRv5 + Apertus-70B Reader + grounding | dev 240 / val 80 | **0.993 / 0.998** extraction |
| Prompt rewrites (v3, v2.1) | dev 229 | 0.975 / 0.986: rejected |
| Prompted 70B / 8B auditor | val (gold extractions) | balanced accuracy 0.947 / 0.766 |
| Fine-tuned 8B Auditor | val (gold extractions) | balanced accuracy 0.957 |
| Full system from PDFs (Reader + Auditor + guardrail) | val 80 | **balanced accuracy 1.000** |
| Kaggle 1: structured baseline + fine-tuned Auditor | test (public) | 0.539 |
| Kaggle 2: this system | test (public) | **0.979** |

Remaining dev errors (what a next version would address):
* a header table whose values sit one row below their labels;
* one subtotal misread;
* one UID the OCR garbled beyond recovery;
* a logo read as an invoice number.

## 8. Cost and time

| Item | Amount |
|---|---|
| HF Jobs spend to date | about 6.5 USD of the 10 USD budget (fine-tune 2.70, smoke tests ~0.5, 2 Auditor inference runs 3.1, OCR ~0.4) |
| Reader | gateway (provided) |
| Wall time for 200 invoices | OCR ~15 min (24 CPU jobs in parallel) + Reader ~3 min (8 parallel requests) + Auditor ~20 min (one H200, model load included) |
| One invoice, end to end | under a minute |

## 9. How to run it

```bash
make ocr-jobs                 # 1. OCR all PDFs in the HF dataset (24 CPU jobs)
make ocr-pull                 #    download the OCR shards
make read SPLIT=test          # 2. Apertus-70B Reader -> out/rd_test.csv
make audit-prompts SPLIT=test # 3. case files + Auditor prompts (uploaded to the dataset)
make audit-job SPLIT=test     # 4. fine-tuned Auditor on an H200 job
make decide SPLIT=test        # 5. Auditor answers + guardrail -> out/audit_trail.jsonl
make submission SPLIT=test    # 6. submission.csv, validated with the organisers' reader
make unit                     # offline unit tests of the Reader (25 tests; 67 with the organisers' scorer tests)
```

* **Configuration** lives in `src/elsinore/settings.py`; nothing else hard-codes a company, path or model.
  * `ELSINORE_BUYER`: a JSON file with another buyer's name, address and UID.
  * `ELSINORE_DB`: the company records.
  * `READER_MODEL`: the Reader's model.
  * `ELSINORE_VETO=hard`: only for measuring the Auditor with a minimal guardrail.
* **Gateway:** `LLM_BASE_URL`, `LLM_API_KEY`. **HF Jobs:** `HF_TOKEN`. Secrets are never in code.

### Code map
```
src/elsinore/
  settings.py         buyer profile, paths, model ids (env-overridable)
  reader/             the Reader
    text.py           perception output -> page text, QR-bill
    prompt.py         instructions + strict JSON schema
    lexicon.py        DE/FR/IT/EN labels (one place)
    amounts.py        money parsing + tolerances
    identifiers.py    IBAN registry / UID / references
    rules.py          21 grounding rules, in order
    pipeline.py       Reader (injectable LLM)
  casefile.py, tools.py, evidence.py   case file from the records
  auditor.py, traces.py                Auditor checklist + prompts
  reference_policy.py                  the payment controls (guardrail)
scripts/   ocr_job.py, reader.py, make_prompts.py, infer_job.py, apply_auditor.py, make_submission.py,
           ft_job.py (fine-tune), build_sft_data.py (training data), score_extraction.py
tests/test_reader.py   unit tests (synthetic invoices, fake model)
```

## 10. Before the deadline
1. Make the adapter repo `aaaaardi/apertus-v1.5-8b-elsinore-auditor` **public**.
2. List all three models of section 4 in the report.
3. Open the final lockbox once (80 invoices) and report its score as the honest estimate.
