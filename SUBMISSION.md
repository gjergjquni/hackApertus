# Submission kit (sprintd form)

## Project title
ELSINORE Invoice Auditor: Apertus reads every invoice, checks it and explains whether to pay it

## Description

**The problem, in the case partner's words**
"Every month the accounts-payable team receives a large volume of vendor invoices, in several languages and
several formats. Some arrive as clean digital PDFs; others as scans or phone photos. Add to that the reality
of invoice data: some invoices carry clerical errors, and some are attempts at fraud. Spotting these by eye is
slow, and a single missed error can mean paying something that should have been blocked." (Artificialy)
The data is sensitive and multilingual, so it must run on-prem, on Apertus.

**Our solution**
An automatic first check for accounts payable. For every invoice (German, French, Italian or English; digital
PDF, scan or phone photo) it extracts the printed fields and decides pay or hold. Every hold comes with a
plain-language reason, for example "the IBAN differs from the one registered for this vendor", so the clerk
checks one thing instead of re-reading the invoice. Kaggle public score 0.99807, from the pipeline alone, and a
full rerun from the PDFs reproduces the submitted results.

**How it works (what is real, what is mocked)**
1. PP-OCRv5 (open weights, CPU) reads scans and photos; digital PDFs give their text directly; the payment
   QR code is decoded.
2. Apertus v1.5 70B reads the text and fills the invoice form (number, dates, vendor, address, UID, IBAN,
   reference, amounts).
3. About 35 rules verify every value with check digits, the QR code, arithmetic and label positions, and
   change it only on evidence: to a value printed on the invoice, or to empty when the model's value is printed
   nowhere. 94% of the test field values are exactly what Apertus returned.
4. A case file is built from the company database: vendor list, blacklist, payment history.
5. Apertus v1.5 8B, fine-tuned by us with LoRA, answers seven questions (complete, identifiers valid, known
   vendor, not blacklisted, bank details trusted, not already paid, amounts add up), with evidence and a
   reason for the clerk. 14 payment controls in code can block a payment but never approve one: on test the 8B
   agreed with them on 187 of 200 invoices, and the 13 it wanted to pay (mostly VAT arithmetic) were held.

Real: all models, the full pipeline, the company database, the Kaggle scores, `make reproduce` (rebuilds the
submitted file byte for byte). Mocked: the invoices and the company are synthetic, provided by the organisers.
During the event the 70B ran on the CSCS/Keera gateway and the 8B on rented GPUs; on-prem the same open
models run on local servers (`make predict`). There is no clerk-facing user interface yet.

**What is next with four more weeks**
- A review screen for clerks: invoice, fields and reason side by side, one click to approve or correct.
- Learning from corrections: each clerk correction becomes a training example.
- Faster and smaller: OCR on GPU, a quantised 70B on one GPU, shorter Auditor answers, each re-measured.
- Connection to the ERP (SAP, Abacus, Bexio) for vendor data and payment release.

## Demo video script (max. 2 minutes)

| Time | Show | Say |
|---|---|---|
| 0:00-0:15 | Slide 2 (the problem) | "Accounts payable gets hundreds of invoices in four languages, some with errors, some fraudulent. We built an auditor on Apertus that checks every one." |
| 0:15-0:40 | Slide 4 (diagram) | "Apertus 70B reads the invoice. Our checks verify every value against check digits, the QR code and the arithmetic. A fine-tuned Apertus 8B answers seven audit questions and explains the decision; code controls can only block a payment." |
| 0:40-1:20 | Terminal: `make reproduce` and one invoice's line in `out/audit_trail.jsonl` (e.g. doc-ea01) next to its PDF | "Here a vendor uses a real company's name but a different UID, and its IBAN belongs to another vendor. The system holds it and says why." |
| 1:20-1:40 | Slide 7 (results) | "0.998 on the Kaggle leaderboard, from the pipeline alone, and every number is reproducible from the repo." |
| 1:40-2:00 | Slide 8 (deployment) | "Open Swiss models on your own hardware: no invoice leaves the building." |

## Checklist
- [x] GitHub repo public, latest work merged into the default branch
- [x] Hugging Face adapter `aaaaardi/apertus-v1.5-8b-elsinore-auditor` public
- [x] Team members filled in `technical_report.md`, PDF re-exported
- [ ] Demo link filled in `technical_report.md`, PDF and ZIP re-exported
- [ ] Demo video recorded and uploaded (URL)
- [x] ZIP: `InnovateZ_Pitch.pdf` + `InnovateZ_Report.pdf`
- [ ] Kaggle: tick ref 59382057 (v10, 0.99807) and ref 59372077 (v6, 0.99807); NOT 59381581, 59375881, 59374020, 59373656
- [ ] Tell the organisers v9 was a hand edit and is not ours
- [ ] Keys pasted into chat revoked
