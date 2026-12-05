# How our invoice auditor works, and what comes next

Written for the team, so everyone can explain the system as if they built it, and for preparing both
judging sessions. Every number is measured (source in brackets) unless it is marked **estimate**.

---

## Part 1. The architecture, step by step

### The job in one sentence
An accounts-payable clerk receives an invoice (a PDF, often a phone photo or a scan) and must
(1) type its key fields into the system and (2) decide whether it may be paid automatically or must be held
for a human. We automate both.

### The picture

```
 PDF ──► 1. READ THE PAGE ──► 2. EXTRACT FIELDS ──► 3. VERIFY & CORRECT ──► 4. CASE FILE ──► 5. DECIDE ──► pay / hold
          PP-OCRv5 (CPU)       Apertus-70B           ~35 rules               company DB      Apertus-8B      + reasons
          + QR-code decoder    (reads text,          (check digits, QR,      (vendors,       (fine-tuned)
                               fills a JSON form)    arithmetic, layout)     blacklist,      + guardrail
                                                                             paid invoices)  (can only block)
```

### Step 1. Read the page
- **What:** a digital PDF already contains its text, so we take it directly. A scan or photo is turned into
  text by **PP-OCRv5** (open weights, small "mobile" models, runs on CPU). It also gives the position of every
  line, which step 3 uses.
- **Also:** we decode the **payment QR code** (Swiss QR-bill or European EPC/SEPA code). It holds the IBAN,
  amount, reference and vendor address exactly, with no OCR error possible.
- **Why this and not a vision model:** we tried letting Apertus read the page images directly. It scored
  0.34 (70B) and 0.29 (8B) on 40 dev invoices, far below OCR plus text (docs/EXPERIMENTS.md).
  PP-OCRv5 is open, small, runs on-prem without a GPU, and handles German, French, Italian and English.

### Step 2. Extract the fields
- **What:** **Apertus v1.5 70B** reads the OCR text and fills a fixed JSON form: invoice number, issue
  and due dates, currency, vendor name, address, UID, IBAN, payment reference, subtotal, total, VAT rows.
  The output is constrained by a strict JSON schema, at temperature 0.
- **Two views:** for scans we send the text twice, once as rows (left to right) and once with columns kept
  in place, and keep the second only for the invoice number, which often sits under its label in a header
  table. Both calls run at the same time.
- **Why the 70B:** this is the open-ended, language-heavy part (hundreds of layouts, four languages, vendor
  versus buyer, invoice date versus delivery date). The biggest Apertus model does it best without training,
  and the rules in step 3 catch what it gets wrong.

### Step 3. Verify and correct (the "trust but verify" layer)
- **What:** about 35 small, named rules (`src/elsinore/reader/rules.py`) check every answer against hard
  evidence and correct it only when the evidence is unambiguous. Examples:
  - the IBAN must pass its mod-97 check digits, or come from the QR code;
  - the Swiss UID must pass its mod-11 check digit; the buyer's own UID is never the vendor's;
  - a total must actually be printed on the invoice, and subtotal + VAT must equal the total;
  - a date belongs to the label printed directly above it (computed from OCR line positions);
  - printed typos are kept as printed (the checks look for misprints, so we must not "fix" them).
- **Why:** a language model is a strong reader but sometimes takes a neighbouring value. Check digits and
  arithmetic are free, exact and explainable. Every correction is written to a trail with its reason.

### Step 4. Build the case file
- **What:** code looks the invoice up in the company database (`data/elsinore.sqlite`): is the vendor
  registered, does the IBAN match the registered one, is anything blacklisted, was this invoice number
  already paid? Plus check digits and arithmetic. The result is a list of facts with their sources, no verdicts.
- **Why:** the decision model should reason over verified facts, not raw text. Nothing is hard-coded: give
  it another company's database and buyer profile and it works unchanged.

### Step 5. Decide
- **What:** a fine-tuned **Apertus v1.5 8B** reads the case file and answers seven questions, each with the
  evidence it used and a short reason: complete? identifiers valid? known vendor? not blacklisted? bank details
  trusted? not already paid? amounts add up? Then pay or not_pay with a one-paragraph explanation.
- **How it was trained:** LoRA (rank 16) on 687 example decisions written by the 70B as teacher and filtered
  for consistency; 2 epochs, 32 minutes on one H200 GPU, about 2.70 USD (experiments/log.csv, runA).
- **Guardrail:** after the model, code re-checks 14 payment controls. It can only turn pay into hold,
  never the reverse. On the test set it held 13 invoices the 8B wanted to pay (9 arithmetic, 2 missing total,
  2 IBAN differs). The 8B never held an invoice the controls passed, so **the final pay/hold column equals
  the code controls on all 200 test invoices**. Be precise when asked: Apertus 70B extracts the fields every
  control runs on; the 8B gives the checklist, the clerk's reason and a second opinion (agrees on 187 of 200).
- **Why a small fine-tuned model:** the decision is narrow and repetitive, so a small model learns it well,
  runs on one modest GPU, and gives a readable reason a clerk can check.

### What it achieves
| | Result | Source |
|---|---|---|
| Kaggle public score, final submissions v10 and v6 | 0.99807 (v8 had 0.99884 with a rule we removed, see the report's disclosure) | experiments/log.csv kaggle-10 |
| Extraction on 400 labelled invoices | dev 0.9996 / val 0.9990 / final 1.0000 | log.csv reader-v10 |
| Honest held-out estimate (lockbox, opened once with v5) | extraction 0.9798, decision BA 0.914 | log.csv lockbox |
| Reproducible | `make reproduce`: same CSV byte for byte, Reader replayed from cache | this machine, 2026-12-05 |
| Full rerun from the PDFs | new OCR jobs, 70B with empty cache, 8B on a new GPU job: **byte-identical CSV** | log.csv fresh-*, docs/FINAL_AUDIT.md |
| Decision accuracy, 8B alone / with guardrail | val 0.926 / 1.000, final 0.979 / 1.000 (both sets were used in development) | log.csv fresh-auditor |

---

## Part 2. Answers to the organisers' questions

### Speed, measured today on this machine
| Step | Size per invoice | Time per invoice | Where measured |
|---|---|---|---|
| 1. OCR (PP-OCRv5 mobile, CPU) | 2 pages typical | **~13 s per scanned page** (4 vCPU); 0 s for digital PDFs | 12 test PDFs, 24 pages, 4.4 min |
| 2. Reader (Apertus-70B) | 2 calls x ~2,200 tokens in, ~300 out | **8.2 s** median (was 17.5 s before the two calls ran in parallel); **600 invoices in 6.8 min** at 24 parallel requests | shared gateway, uncached |
| 3.+4. Rules + case file | | **~20 ms** | all 200 test invoices |
| 5. Auditor (fine-tuned 8B) | ~1,400 tokens in, ~560 out | 368 invoices in 14.2 min on one H200, incl. model loading | log.csv fresh-auditor |

**One invoice end to end:** about 8 s (digital PDF) to about 35 s (2-page scan on CPU), plus the Auditor's
answer: about 10 s on one mid-range GPU (**estimate**: 560 tokens at roughly 50 tokens/s single stream).
The slowest piece is CPU OCR, not the language models.

### VRAM (estimate: weights x bytes per weight, plus room for the cache)
| Model | Precision | Weights | Fits on |
|---|---|---|---|
| Auditor, Apertus 8B + LoRA | bf16 | ~16 GB | one 24 GB GPU (L4, A10, RTX 4090); training peaked at 31.1 GB (log.csv runA) |
| Reader, Apertus 70B | bf16 | ~140 GB | 2 x 80 GB GPUs (tight) or 4 x 80 GB |
| Reader, Apertus 70B | FP8 | ~70 GB | 1 x 80 GB H100 (tight) or 2 x 80 GB |
| Reader, Apertus 70B | 4-bit (AWQ/GPTQ) | ~40 GB | 1 x 48-80 GB GPU (accuracy to be re-measured) |
| PP-OCRv5 mobile | | small | CPU, no GPU needed |

### Can it handle 1,000 invoices per hour?
Yes. Measured for the language models, estimated for OCR:
- **Reader (70B):** 600 invoices in 6.8 minutes with 24 requests in parallel, about **5,300 per hour**
  (shared event gateway).
- **Auditor (8B):** 368 invoices in 14.2 minutes on one H200, about **1,600 per hour**.
- **OCR is the real limit:** at 13 s per page on 4 CPU cores, 2,000 scanned pages per hour need about 7
  such machines, or one GPU running the same OCR models (seconds become fractions of a second per page).
- **OCR rerun, measured:** 600 invoices in 27 minutes on 24 cloud CPU jobs (8 vCPU each), including setup.

### How it would be used in practice
- **Straight-through processing:** clean invoices from known vendors are paid without a human touching them.
- **A review queue for the rest:** every hold comes with the reason in plain language ("IBAN differs from
  the registered one", "invoice number already paid") and the facts behind it, so the clerk checks one thing
  instead of re-reading the whole invoice.
- **Fraud and error catching** that people miss when tired: changed bank details, look-alike vendor names,
  duplicate invoices, arithmetic that does not add up, invalid UIDs.
- **Audit trail:** every field correction and every decision is logged with its reason, which internal and
  external auditors need.

### Can it be deployed on-prem / sovereign?
Yes. Every model is open weights (PP-OCRv5, Apertus 70B, Apertus 8B + our LoRA), the database is a local
SQLite file, and `make predict` runs the whole chain on one machine with no external API (PR #1).

---

## Part 3. What to change, and why

### Already done today
| Change | Effect | Proof |
|---|---|---|
| The Reader's two calls run in parallel | latency per invoice 17.5 s -> 8.2 s | same CSV byte for byte (`make reproduce`, levels 1-3) |

### Worth doing next (ordered by value for the time it takes)
1. **Done:** the technical report's deployment section has the measured table; the full audit is in
   `docs/FINAL_AUDIT.md`. Next code clean-up: move the v1 code to `legacy/`, pin the job dependencies.
2. **A small review screen for the clerk** (half a day): upload a PDF, see the fields, the decision and its
   reasons, with the evidence highlighted. This is what makes it sellable and what the second jury will
   understand. The repo has an older web app (`make app`) that only covers the v1 pipeline.
3. **GPU OCR** (an hour to set up): run the same PP-OCRv5 models on a GPU. Removes the main latency and the
   main throughput limit; no accuracy change expected, but re-measure on the 400 labelled invoices.
4. **Shorter Auditor answers** (needs a re-train): the 560 generated tokens per invoice are the Auditor's
   whole latency. Keeping only the questions that fail would cut that substantially. Re-measure decision
   accuracy before adopting.
5. **Quantised 70B** (FP8 or 4-bit) to fit the Reader on one GPU. Re-measure extraction on the 400 labelled
   invoices; adopt only if it stays at the current level.
6. **Feedback loop:** every correction a clerk makes becomes a new training example for the Auditor and a
   test case for the rules. This is how the system improves in production.

### What not to change before the judging
The extraction rules and the decisions: the submitted file is final, and any change now would need the full
validation cycle again.

### The selling points, in three lines
- Pays the routine invoices automatically and explains every hold in plain language.
- Catches fraud patterns (changed IBAN, duplicates, unregistered vendors) with checks that can be audited.
- Runs entirely on Swiss, open models on the customer's own hardware: no invoice leaves the building.
