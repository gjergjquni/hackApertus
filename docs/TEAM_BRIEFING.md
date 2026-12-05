# Team briefing: know the ELSINORE auditor like the back of your hand

InnovateZ (Jeta, Gjergj, Egzona, Ardi, Olta). Read this once end to end before each judging session.
Every number comes from `experiments/log.csv` or `docs/FINAL_AUDIT.md`. If a judge asks for a number
that isn't here, say "we didn't measure that", never guess.

---

## 1. The 30-second version (for the partner jury)

> Accounts payable gets hundreds of invoices a month, in four languages, as PDFs, scans and phone photos.
> Some contain mistakes, some are fraud. We built an auditor on Apertus that reads every invoice, checks
> every value against hard evidence and the company's records, and decides **pay** or **hold**. Every hold
> comes with a plain-language reason, so the clerk checks one thing instead of re-reading the invoice.
> It scores **0.998** on the leaderboard, runs from the PDFs to the CSV with no manual step, and uses only
> open models that run on the company's own hardware: no invoice leaves the building.

**The one idea to remember:** *Apertus reads and explains; code verifies; code can only block a payment,
never approve one.* An LLM is a strong reader but can't be trusted with arithmetic or check digits, so
anything code can verify exactly, code verifies.

---

## 2. The pipeline, step by step (for the Artificialy technical jury)

```
PDF ─► 1 READ PAGE ─► 2 EXTRACT ─► 3 VERIFY ─► 4 CASE FILE ─► 5 AUDIT ─► 6 GUARDRAIL ─► CSV
       PP-OCRv5        Apertus 70B   35 rules     company DB     Apertus 8B   14 controls
       + QR decoder    JSON schema   (code)       (code)         + our LoRA   (block only)
```

| # | Step | What it does | Why this way | Code |
|---|---|---|---|---|
| 1 | Read the page | Digital PDF: take its text layer. Scan/photo: **PP-OCRv5** (open weights, CPU) gives text lines with positions. Payment **QR codes** (Swiss QR-bill, EPC/SEPA) are decoded on every page. | We measured Apertus reading page images directly: 0.34 (70B) and 0.29 (8B) on 40 dev invoices. OCR + text reading is far better. The QR code holds the IBAN, amount and reference with zero OCR error. | `scripts/ocr_job.py`, `elsinore/reader/paymentcodes.py` |
| 2 | Extract | **Apertus v1.5 70B** fills a strict JSON schema (number, dates, currency, vendor, address, UID, IBAN, reference, subtotal, total, VAT rows). Temperature 0, seed 0. Scans are sent in two views at once: rows, and columns kept in place (the number often sits under its label in a header table). | This is the open-ended part: hundreds of layouts, four languages, vendor vs buyer, issue date vs delivery date. The biggest Apertus does it best with no training. | `elsinore/reader/pipeline.py`, `prompt.py` |
| 3 | Verify | **35 named rules** check every value against evidence and change it **only** to a value printed on the invoice, or to null if the model's value is printed nowhere. IBAN mod-97, UID mod-11, QR payload, subtotal + VAT = total, a date belongs to the label above it. Every change is logged with its reason. | Exact, free and explainable. The competition scores the value **as printed**, even a wrong total, so we never "correct" the invoice, only what the model misread. **94%** of the final test values are exactly what Apertus returned. | `elsinore/reader/rules.py` |
| 4 | Case file | Code looks the invoice up in `elsinore.sqlite` (vendors, blacklist, paid invoices) and lists facts with their sources: registered? IBAN matches? blacklisted? already paid? amounts add up? Facts only, no verdicts. | The decision model reasons over verified facts, not raw OCR. Nothing is hard-coded: another company's database and buyer profile work unchanged. | `elsinore/casefile.py`, `tools.py` |
| 5 | Audit | **Apertus v1.5 8B + our LoRA** answers 7 closed questions, each citing evidence lines from the case file: complete? identifiers valid? known vendor? not blacklisted? bank details trusted? not already paid? amounts add up? Then pay/not_pay and a reason for the clerk. | The decision is narrow and repetitive: a small fine-tuned model learns it, runs on one 24 GB GPU, and writes a reason a clerk can check. Fine-tuned 8B beat the prompted 70B on val (BA 0.957 vs 0.947) and the prompted 8B (0.766). | `elsinore/auditor.py`, `scripts/infer_job.py`, `scripts/local_auditor.py` |
| 6 | Guardrail | **14 payment controls** in code. If any fails, `pay` becomes `not_pay`. Never the reverse. An answer citing a non-existent evidence line is discarded; no valid answer means `not_pay` (fail safe). | A missed fraud costs far more than one extra human check. | `elsinore/reference_policy.py`, `scripts/apply_auditor.py` |

### How the 8B was trained (be ready for this question)
- **Data:** the 240 dev invoices plus **counterfactuals** (the same invoices with one fact changed: IBAN
  swapped, vendor blacklisted, number already paid...), so the model sees each failure mode in isolation.
- **Teacher:** Apertus 70B wrote the step-by-step answers; we kept only the 687 of 950 traces whose
  decision matched the label (log.csv teacher-1).
- **LoRA:** rank 16, alpha 32, 2 epochs, 32 minutes on one H200, about 2.70 USD (log.csv runA).
- **Public weights:** `aaaaardi/apertus-v1.5-8b-elsinore-auditor`, revision `8fb7851c`.

### How we found the decision rules
The rulebook "burned", so we tested every candidate rule against the 400 labelled decisions and kept only
rules that **never fire on an invoice that was paid** (`docs/RULES.md`). Rules 1–8 explain 219 of 232
refusals with 0 false holds; the remaining 13 are VAT arithmetic. Signals that **look** suspicious but are
**not** reasons to refuse (they occur on paid invoices): name spelled differently, other address, EUR from a
Swiss vendor, 0% VAT, no payment reference.

---

## 3. The numbers card

| What | Number | Where |
|---|---|---|
| Kaggle public score, final submissions | **0.99807** (v10 and v6, the two selected) | log.csv |
| Extraction, dev 240 / val 80 | 0.9996 / 0.9990 | log.csv reader-v10 |
| **Honest held-out estimate** (lockbox, opened once, v5) | extraction **0.9798**, decision BA **0.914** | log.csv final-lockbox |
| Decision BA val 80: 8B alone / with guardrail | 0.926 / 1.000 | log.csv |
| Test decisions | 92 pay / 108 not_pay (v10) | `submission.csv` |
| Reader speed (70B, shared gateway) | 8.2 s median per invoice; ~5,300 invoices/h at 24 parallel | FINAL_AUDIT §7 |
| Auditor speed (8B, one H200) | ~1,600 invoices/h incl. loading | FINAL_AUDIT §7 |
| OCR speed (CPU) | ~13 s per scanned page on 4 cores; the bottleneck | FINAL_AUDIT §7 |
| VRAM (*estimate*, weights) | 8B: ~16 GB (one 24 GB GPU) · 70B: 140 GB bf16 / 70 GB FP8 / ~40 GB 4-bit | report §2 |
| 1,000 invoices/hour? | Yes for both models (measured). OCR needs ~7 × 4-core machines or one GPU | report §2 |

**Why the honest estimate matters:** the 1.000 scores are on sets we developed against. The lockbox was
opened once with v5: 0.9798 × 0.914 is what we expect on invoices we have never seen. Saying this
**out loud** is a strength: Artificialy weights evaluation procedure as "the most important metric".

---

## 4. The fresh run of 2026-12-05 (proof of reproducibility)

On the last morning we reran everything from scratch on one 16-core Windows PC, with nothing reused:

| Step | Result |
|---|---|
| OCR (PP-OCRv5, 14 CPU workers) | 200 test invoices in 107 min; text identical to the first run on **200/200** |
| Reader (Apertus 70B, empty cache) | 382 new calls, 0 failures; extraction identical on **199/200** |
| Validation, 80 labelled invoices | extraction **0.9990** (same as logged) |
| Auditor (fine-tuned 8B, new H200 job) | val BA **0.9255**, 7 false payments, 0 false holds (same as logged) |
| Auditor + guardrail on test | 200/200 valid answers; final CSV identical to v10 on **199/200** rows; 8B = final on 188, guardrail held 12 it wanted to pay, it never held what the controls passed |

**The one difference, explained:** on `doc-ab2d62019076` no invoice number is printed. In v10 the model
left the field empty and a control held the invoice. This time it filled in the purchase-order number,
so the invoice would pass. That is model nondeterminism. We did **not** add a rule for it, because a
rule tuned on a test invoice is exactly what rule 6c(ii) forbids, and we did **not** submit this file:
it differs from v10 on one invoice, so its score would reveal which leaderboard half that invoice is in
(rule 6c(iii)). The answer to "is it reproducible?": OCR 200/200, extraction 199/200, and the
labelled-set scores are identical. The recorded answers (`make reproduce`) rebuild v10 byte for byte.

**Lesson to say out loud:** a 70B model on a shared server is not perfectly deterministic. That's why we
cache every answer by request hash and why the decision runs through code controls.

---

## 5. Hard questions and our answers

**"Who really decides: Apertus or your code?"**
Precisely: every control runs on the fields **Apertus 70B extracted**. The 8B answers the checklist and
writes the reason. On test, the 8B said "pay" on 13 invoices where a control failed (mostly VAT arithmetic)
and the guardrail held them; it never held an invoice the controls passed. So the pay/hold column equals the
code controls. That is by design: the challenge says a production AP system "needs high reliability, enforced
with deterministic and verifiable processes".

**"Why not just rules, no LLM?"**
Our v1 baseline (EasyOCR + rules) scored extraction 0.859 on dev. Rules can't find the vendor's name
among hundreds of layouts in four languages; the 70B can. Rules can check a found value exactly. Each does
what it's good at.

**"Why not Apertus vision?"**
Measured: 0.34 (70B) / 0.29 (8B) on 40 dev invoices; the gateway shrinks images and digits get misread.
OCR + 70B text: 0.99+.

**"Why fine-tune the 8B instead of prompting the 70B for decisions?"**
Measured on val with gold extractions: fine-tuned 8B BA 0.957, prompted 70B 0.947, prompted 8B 0.766. And
the 8B fits one 24 GB GPU, where the 70B needs 2–4 × 80 GB.

**"What happens when it's wrong?"**
Two layers: grounding rules refuse any value printed nowhere (null instead of invented), and the guardrail
can only block. A wrong field makes the invoice more likely to be **held**, not paid. The clerk sees the reason.

**"Did you use the test set?"** (Answer honestly. It's in the report, section 5.)
We viewed some test page images during development. One rule (`slashed_zero_uid`) came from a test
invoice, so we **removed it** and don't submit those versions (v7, v8). Two files scoring 1.00000 (v9, ref 59375881, and a second
"v10", ref 59381581) changed one test total found on a test invoice. They aren't selected, and the rule isn't in
the submitted code. **Our finals: ref 59382057 (v10) and 59372077 (v6), both 0.99807.**
Our submissions come from the pipeline only, and the fresh run proves it.

**"How do you deploy it on-prem?"**
`.env` points the Reader and Auditor at local vLLM servers (commands in `.env.example`); OCR runs on CPU;
the database is a local SQLite file. `make predict` runs the whole chain on one machine. With
`PPOCR_MODEL_DIR` and local model folders it is air-gapped. During the event we used the CSCS gateway and
HF Jobs for speed, which is disclosed in the report.

**"What does it cost?"**
Auditor: one run of 368 invoices took 14.2 min on one H200, about 1.6 USD on HF Jobs, so under half a cent per invoice.
On-prem it's one 24 GB GPU. The 70B is the expensive part: 2–4 × 80 GB GPUs in bf16, one in FP8.

**"How would you make it better?"**
1) Clerk review screen (invoice, fields and reason side by side, one-click approve/correct). 2) Every
correction becomes a training example. 3) OCR on GPU (removes the bottleneck). 4) Quantised 70B on one
GPU, re-measured on the 400 labelled invoices before adopting. 5) ERP connection (SAP, Abacus, Bexio).

**"Can you sell it?"**
Mid-size Swiss companies process thousands of invoices a month by hand. We automate the routine ones and
turn every exception into a one-line reason. It runs on their own hardware with Swiss open models, which
is exactly what regulated finance teams need for data protection.

---

## 6. Rules compliance in one table

| Kaggle rule | How we meet it |
|---|---|
| 6a(i) Apertus at the core | 70B extracts every field; fine-tuned 8B answers every checklist; code only checks/corrects/combines |
| 6a(iii) Runtime: Apertus + open-weights only | PP-OCRv5 (open), Apertus 70B, Apertus 8B + public LoRA. No closed model at runtime |
| 6a(iv) On-prem deployable | `make predict` on one machine with vLLM; air-gapped option |
| 6a(v) Every model disclosed | report §2 "Models used", including Claude and ChatGPT as development tools |
| 6c No hand answers / test labels | Every answer is pipeline output; v7/v8/v9 not selected (report §5 disclosure) |
| 7c Commit + weights named | report §7 |
| 7d Rerun reproduces | `make reproduce` byte-identical offline; fresh run from the PDFs in section 4 |

---

## 7. Demo (2 minutes)

| Time | Show | Say |
|---|---|---|
| 0:00–0:15 | Slide 2 | "Hundreds of invoices, four languages, some wrong, some fraud. One missed error means paying what should be blocked." |
| 0:15–0:40 | Slide 4 (architecture) | "Apertus 70B reads the invoice. Our checks verify every value. A fine-tuned Apertus 8B answers seven audit questions and explains. Code can only block a payment." |
| 0:40–1:20 | One line of `out/audit_trail.jsonl` next to its PDF | "This vendor uses a real company's name, but the IBAN belongs to another vendor. Held, and here's why." |
| 1:20–1:40 | Slide 7 (results) | "0.998 on the leaderboard, from the pipeline alone, rerun from scratch today with the same result." |
| 1:40–2:00 | Slide 8 (deployment) | "Open Swiss models on your hardware: no invoice leaves the building." |
