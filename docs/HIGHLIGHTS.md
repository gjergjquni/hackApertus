# What we did that is worth telling: the highlights list

InnovateZ (Jeta, Gjergj, Egzona, Ardi, Olta). Every item is measured (`experiments/log.csv`,
`docs/FINAL_AUDIT.md`) unless marked *estimate*. Columns: R = technical report section where it already is,
S = the slide it belongs on, D = ✔ if it is in the 2-minute demo.

**Not on the slides yet** (checked against `pitch/deck.html`): #12 fine-tuned 8B beats the prompted 70B
(0.957 vs 0.947), #13 the 687 teacher traces, #14 counterfactuals, #15 the fine-tune cost, #5 QR codes, #6 two
views, #29 the honest lockbox estimate (0.9798 / 0.914), #36 FADP, #39 the cost per invoice.

## A. Design ideas (the "why it's clever")

| # | Highlight | One line to say | R | S | D |
|---|---|---|---|---|---|
| 1 | **Apertus reads, code checks, code can only block** | An LLM is a great reader but can't be trusted with arithmetic or check digits, so code verifies anything that can be verified exactly. | 1, 3 | 5 | ✔ |
| 2 | **Block-only guardrail** | 14 payment controls can turn pay into hold, never hold into pay. Fail-safe: if there's no valid answer, the invoice is held. | 3 | 5 | ✔ |
| 3 | **Printed-or-null grounding** | 35 named rules: a value printed nowhere on the invoice becomes null, never invented. Every change is logged with its reason. | 2, 3 | 4 | |
| 4 | **We score what's printed, not what's "right"** | The competition scores the value as printed, even a wrong total, so we never "correct" an invoice, only the model's misreads. | 3 | | |
| 5 | **Swiss payment standards built in** | Swiss QR-bill and EPC (SEPA) QR codes decoded on every page give the IBAN, amount and reference with zero OCR error. IBAN mod-97, UID mod-11, RF reference. | 2 | 4 | |
| 6 | **Two views of every scan** | The 70B reads each scan as rows and as a layout that keeps columns in place, so the invoice number is found under its label in header tables. | 2, 5 | 4 | |
| 7 | **Case file of facts, not verdicts** | Code looks the invoice up in the company database (vendor, IBAN, blacklist, already paid) and gives the 8B facts with their sources. | 2 | 6 | |
| 8 | **7-question audit checklist with citations** | The 8B answers 7 closed questions, each citing an evidence line. A citation of a line that doesn't exist is rejected by code. | 3 | 6 | ✔ |
| 9 | **A reason for every hold** | The clerk reads one sentence instead of re-reading the invoice. | 7 | 3, 6 | ✔ |
| 10 | **Prompt-injection safe** | Invoice text is treated as data, never as instructions. One invoice per call, strict JSON schema. | 3 | | |
| 11 | **Nothing hard-coded** | The buyer identity is configuration and the company records are a SQLite file, so another company plugs in its own. | 7 | 9 | |

## B. Models and training

| # | Highlight | Number | R | S | D |
|---|---|---|---|---|---|
| 12 | **Fine-tuned Apertus 8B beats the prompted 70B** on decisions | balanced accuracy (BA) on val: 0.957 vs 0.947; prompted 8B 0.766 | 3 | 6 | |
| 13 | **Teacher-student training**: the 70B wrote the reasoning, the 8B learned it | 950 traces, kept the 687 whose decision matched the label (72%) | 3 | 6 | |
| 14 | **Counterfactual training data**: the same invoice with one fact changed (IBAN swapped, vendor blacklisted, already paid) | the model sees each failure mode in isolation | 3 | | |
| 15 | **Cheap fine-tune** | LoRA r16, 2 epochs, 32 min on one H200, ~2.70 USD, peak 31.1 GB | 3 | 8 | |
| 16 | **Pre-declared ship rule**: we wrote down the acceptance bar before seeing the results | no cherry-picking | 5 | | |
| 17 | **Public weights** | `aaaaardi/apertus-v1.5-8b-elsinore-auditor` @ `8fb7851c` | header | 10 | |
| 18 | **Vision tested and rejected on evidence** | Apertus reading page images: 0.34 (70B) / 0.29 (8B), vs OCR + text above 0.99 | 5 | | |
| 19 | **Decision rules mined from the 400 labelled invoices** | kept only rules that never fire on a paid invoice; rules 1–8 explain 219 of 232 refusals with 0 false holds | 4 | | |

## C. Speed: what we ran in parallel

| # | Highlight | Number | R | S | D |
|---|---|---|---|---|---|
| 20 | **OCR split across workers** | 24 cloud CPU workers: 600 invoices in 27 min. Locally, 14 workers: 200 invoices in 107 min on one PC | 2 | 8 | |
| 21 | **24 Reader requests at once** | 600 invoices in 6.8 min, ~5,300 per hour | 2, 7 | 8 | ✔ |
| 22 | **Both views sent at the same time** | 8.2 s per invoice instead of 17.5 s | 2, 7 | 8 | |
| 23 | **Auditor batched 16 at a time** | 368 invoices in 14.2 min on one H200, ~1,600 per hour | 2, 7 | 8 | |
| 24 | **The decision is ready before the explanation** | the controls take 20 ms, so the 8B's reason can follow afterwards | 2, 7 | 8 | |
| 25 | **Answer cache by request hash** | reruns cost nothing and replay exactly | 2, 8 | | |
| 26 | **1,000 invoices per hour: yes** | both models measured above 1,000/h; OCR is the bottleneck (fix: GPU) | 7 | 8 | ✔ |
| 27 | **Memory** (*estimate*) | 8B ~16 GB (one 24 GB GPU); 70B 70 GB in FP8, 140 GB in bf16 | 2, 7 | 8 | |

## D. Proof and honesty (what wins the technical jury)

| # | Highlight | Number | R | S | D |
|---|---|---|---|---|---|
| 28 | **Leaderboard** | 0.99807 public, both final picks (v10, v6) | 1 | 7 | ✔ |
| 29 | **Splits by vendor + a lockbox opened once** | honest estimate on unseen invoices: extraction 0.9798, BA 0.914 | 4, 5 | 7 | |
| 30 | **Every run logged, failures included** | `experiments/log.csv` | 5 | | |
| 31 | **Full rerun from scratch, today** | OCR 200/200 identical, extraction 199/200, val scores identical | 1 | 7 | ✔ |
| 32 | **Byte-identical replay** | `make reproduce` rebuilds the submitted CSV byte for byte, offline, on Windows and Linux | 8 | 7 | optional |
| 33 | **We removed a rule that scored higher** | it came from a test invoice; we dropped it and gave up 0.99884 to stay within the rules | 5 | | |
| 34 | **We found nondeterminism and didn't patch it** | one test invoice changed on rerun; a fix tuned on test would break the rules | 6 | | |
| 35 | **Who decides, measured** | the 8B never held an invoice the controls passed; the guardrail caught its 13 arithmetic slips on test | 3 | 5 | |

## E. Product and business

| # | Highlight | Line | R | S | D |
|---|---|---|---|---|---|
| 36 | **On-prem, Swiss open models** | no invoice leaves the building; fits Swiss data protection (FADP) | 2, 7 | 8, 9 | ✔ |
| 37 | **Clerk sees only exceptions** | 108 of 200 test invoices held, each with a reason | 7 | 3 | ✔ |
| 38 | **Catches bank-detail fraud** | IBAN belonging to another vendor, unknown company ID (doc-ea01) | 7 | 6 | ✔ |
| 39 | **Cost** | Auditor under half a cent per invoice on rented GPU | 7 | 9 | |
| 40 | **Roadmap** | review screen where corrections become training data, GPU OCR, quantised 70B, ERP connectors | 7 | 10 | |

## The 5 to put in the demo if nothing else

1. **#38** live: doc-ea01, the IBAN belongs to another vendor, held with a reason.
2. **#1 / #2**: Apertus reads, code checks, code can only block.
3. **#12**: the fine-tuned 8B beats the prompted 70B.
4. **#31**: rerun from scratch today, same result.
5. **#26 / #36**: over 1,000 per hour, on your own hardware.
