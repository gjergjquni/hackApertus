# 7-minute pitch: speaker script

Goes with the 10 slides in `pitch/deck.html` / `InnovateZ_Pitch.pdf`. About 950 spoken words, about 140
words a minute, so roughly 6:45 with pauses and 15 seconds to spare. Every number comes from
`technical_report.md`, `docs/FINAL_AUDIT.md` or `experiments/log.csv`.

Timing at a glance:

| # | Slide | From | Length |
|---|---|---|---|
| 1 | Title | 0:00 | 0:20 |
| 2 | The problem | 0:20 | 0:40 |
| 3 | Our solution | 1:00 | 0:40 |
| 4 | How it works | 1:40 | 1:00 |
| 5 | Apertus reads, code verifies | 2:40 | 0:50 |
| 6 | Seven questions | 3:30 | 0:50 |
| 7 | Results: measured at every step | 4:20 | 1:00 |
| 8 | Deployment | 5:20 | 0:40 |
| 9 | Why a company would buy it | 6:00 | 0:30 |
| 10 | Next steps, thank you | 6:30 | 0:30 |

If you run long, cut the lines marked *(optional)*.

---

## 1 · Title (0:00 – 0:20)

> To pay, or not to pay: for an accounts-payable team, that question comes up hundreds of times a month.
> We are InnovateZ, and we built an invoice auditor on Apertus. It reads every invoice, checks it, and
> decides whether to pay it or hold it, with a reason for every hold. It scores 0.998 on the Kaggle leaderboard.

## 2 · The problem (0:20 – 1:00)

> Meet Elsinore Research AG in Basel. The one employee who checked every invoice has just left.
> The invoices keep coming: German, French, Italian, English. Some are clean PDFs, some are scans,
> some are phone photos. Some contain clerical errors, and some are attempts at fraud: a changed IBAN, a fake
> vendor, an invoice sent twice.
>
> Checking all of that by eye is slow, and one missed error means money is gone. And because invoices hold sensitive
> data, nothing may leave the building. So it has to run on-prem, on open models: on Apertus.

## 3 · Our solution (1:00 – 1:40)

> Our answer is an automatic first check. An invoice goes in, in any language and any quality.
> Out comes the structured data a payment needs, a decision to pay or hold, and for every hold a plain-language reason
> like "the IBAN differs from the one registered for this vendor."
>
> Routine invoices from known vendors go straight through. The clerk only sees the doubtful ones and knows
> exactly what to check, so they don't have to re-read the whole invoice.

## 4 · How it works (1:40 – 2:40)

> Here is the pipeline. Red is Apertus, grey is code that verifies.
>
> First we get the text. Digital PDFs give it directly. For scans and photos we use PP-OCRv5, an open OCR model
> that runs on a CPU. We also decode the Swiss QR-bill.
>
> Then **Apertus 70B** reads the text and fills the invoice form under a strict JSON schema: number, dates,
> vendor, address, UID, IBAN, amounts.
>
> Next, 35 grounding rules check every value: check digits, the QR code, arithmetic, where the label sits on
> the page. They only change a value on evidence.
>
> Then we build a case file from the company database: the vendor list, the blacklist, the payment history.
> Finally **Apertus 8B**, which we fine-tuned ourselves with LoRA, works through an audit checklist and explains its decision.

## 5 · Apertus reads and explains; code verifies and can only block (2:40 – 3:30)

> This is the design principle the challenge asked for: LLMs are impressive on documents, but payments need
> deterministic guarantees.
>
> 94% of all 3,000 test field values are exactly what Apertus 70B returned. Our rules touched the other 6%,
> and only on evidence: 120 times to a value that is printed on the invoice, 57 times to empty because the
> model's value was printed nowhere.
>
> The fine-tuned 8B agrees with our code controls on 187 of 200 test invoices. In the other 13 it wanted to
> pay, mostly when the VAT didn't add up, and the guardrail held them. The rule is simple:
> **code can block a payment, but it can never approve one.**

## 6 · Seven questions before any payment (3:30 – 4:20)

> These are the seven questions, the same ones a careful clerk would ask. Is the invoice complete? Are the IBAN
> and UID valid? Is the vendor known? Is it not blacklisted? Is this the registered bank account? Has it not already been paid,
> even with different punctuation? Do the amounts add up? We pay only if all seven are yes.
>
> Here is a real hold from the test set. The invoice uses the name of a registered vendor, but the UID is
> different and the IBAN belongs to another vendor. That is a classic impersonation. The system holds it and
> tells the clerk exactly that, in one sentence.

## 7 · Results: measured at every step, honest about the rest (4:20 – 5:20)

> On the Kaggle public leaderboard we score **0.99807**, with extraction accuracy multiplied by decision
> accuracy. The table shows how we got there. A classic OCR-plus-rules baseline reached 0.86 on extraction.
> Our first submission scored 0.54. Adding PP-OCRv5 and the Apertus 70B Reader took us to 0.98, and
> general fixes took us to 0.998.
>
> We split the 400 labelled invoices **by vendor** into development, validation and a locked-away set.
> Every run, including the failures, is logged. *(optional)* Two prompt rewrites made things worse, so we rejected them.
>
> We opened the locked-away set once: 0.98 extraction and 0.91 decisions. That is the number we would quote to a
> customer, not the leaderboard.
>
> A full rerun from the PDFs gives the submitted file **byte for byte**. And one more thing: we had a rule that
> raised our score to 0.9988, but we had found it on a test invoice. So we removed it. **Rules over rank.**

## 8 · Deployment (5:20 – 6:00)

> Everything runs on one rack, with open models only. OCR runs on the CPU. The 70B needs about 70 GB in FP8, so one
> or two GPUs. The 8B Auditor fits on a single 24 GB GPU.
>
> We measured about 5,300 invoices an hour for the Reader and 1,600 for the Auditor, far more than a
> company like Elsinore receives. No external API is called at runtime, so no invoice leaves the building.

## 9 · Why a company would buy it (6:00 – 6:30)

> Three reasons. **Time**: clerks stop retyping invoices and only review the doubtful ones. **Money**: it
> catches changed bank details, fake vendors, duplicates and wrong totals before they are paid. **Trust**:
> every value and every decision is logged with its evidence, ready for the auditors.
> And to adapt it to another company, you swap the database. No code changes.

## 10 · With four more weeks (6:30 – 7:00)

> Next we would build a review screen for the clerk, with the invoice, the fields and the reason side by
> side. Every correction the clerk makes becomes new training data. We would also connect it to the ERP:
> SAP, Abacus, Bexio.
>
> Swiss open models, on your own hardware, with a reason for every decision. Thank you. We are InnovateZ.

---

## Likely judge questions: short answers

- **"Does Apertus really decide, or do your rules?"** In the submitted file the pay/hold column equals the code
  controls on all 200 test invoices. But every control runs on fields the 70B extracted, and the 8B gives the
  checklist answers and the reason. We say it plainly: Apertus reads and explains, and code can only block.
- **"Why is your score below some other teams' 1.000?"** We removed a rule found on a test invoice (0.99884 → 0.99807),
  and we never edited a value by hand. Our final submissions are v6 and v10, and every answer comes from the pipeline.
- **"Isn't 0.998 overfitted?"** Our honest estimate on unseen invoices is 0.98 extraction and 0.91 decisions
  (the locked-away set, opened once). We disclose that test invoices were looked at during development
  (technical report, rule 6c).
- **"Why not let Apertus read the images directly?"** We measured it: the vision variants scored 0.34 (70B) and
  0.29 (8B) on 40 dev invoices. OCR plus the 70B on text was far better.
- **"What does it cost to run?"** One rack on-prem: CPU OCR, one or two 80 GB GPUs for the 70B, and one
  24 GB GPU for the 8B.
