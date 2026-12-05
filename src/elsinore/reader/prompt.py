"""What the Reader sends to Apertus: the instructions, the strict JSON schema, and the evidence
(QR-bill payload + page texts). The buyer is a parameter, never a literal."""

from __future__ import annotations

import json

from ..settings import Buyer
from .text import page_text, qr_bill

MAX_TEXT_CHARS = 40_000

_S = {"type": ["string", "null"]}
_N = {"type": ["number", "null"]}
SCHEMA = {"name": "invoice", "strict": True, "schema": {
    "type": "object", "additionalProperties": False,
    "required": ["number", "issued_on", "due_on", "currency", "issuer", "subtotal", "total", "payment",
                 "vat_amount", "vat_rate", "vat_rows"],
    "properties": {
        "number": _S, "issued_on": _S, "due_on": _S, "currency": _S,
        "issuer": {"type": "object", "additionalProperties": False, "required": ["name", "address", "uid"],
                   "properties": {"name": _S, "uid": _S, "address": {
                       "type": "object", "additionalProperties": False,
                       "required": ["street", "house_number", "zip", "city", "country"],
                       "properties": {k: _S for k in ("street", "house_number", "zip", "city", "country")}}}},
        "subtotal": _N, "total": _N,
        "payment": {"type": "object", "additionalProperties": False, "required": ["iban", "reference"],
                    "properties": {"iban": _S, "reference": _S}},
        "vat_amount": _N, "vat_rate": _N,
        "vat_rows": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                                "required": ["rate_percent", "base", "amount"],
                                                "properties": {"rate_percent": _N, "base": _N, "amount": _N}}},
    }}}


def _v2(b: Buyer) -> str:
    """The prompt measured for Kaggle submission 2: the team's extraction prompt + the Reader's rules.
    Two of its lines disagree with later ones (due_on, vat_rate); later lines win, and code accepts the
    VAT rate as a fraction or in percent. Rewrites scored lower (see PROMPTS)."""
    return f"""You extract data from vendor invoices received by {b.name} \
({b.address_line}, VAT {b.uid}). {b.short_name} is always the CUSTOMER: \
never return {b.short_name}'s name, address or VAT number. The ISSUER is the vendor who sent the invoice.

Return ONLY one JSON object, nothing else, with exactly these keys:
{{"number": str|null, "issued_on": "YYYY-MM-DD"|null, "due_on": "YYYY-MM-DD"|null,
 "currency": "CHF"|"EUR"|null,
 "issuer": {{"name": str|null,
            "address": {{"street": str|null, "house_number": str|null, "zip": str|null,
                        "city": str|null, "country": ISO-3166 alpha-2|null}},
            "uid": str|null}},
 "subtotal": number|null, "total": number|null,
 "payment": {{"iban": str|null, "reference": str|null}},
 "vat_amount": number|null, "vat_rate": number|null}}

Rules:
- Copy every value EXACTLY as printed, character by character, INCLUDING spelling mistakes. \
Never correct a name, a street or a number. If the invoice prints a wrong total, return it.
- number: the invoice number (Rechnungsnummer / Faktura-Nr. / N° facture / Numero fattura / \
Invoice No / Document No). NOT the order number, delivery note, customer number or reference.
- Dates as YYYY-MM-DD. Numeric dates on these invoices are day-month-year ("19.07.24" = 2024-07-19).
- issued_on: invoice date. due_on: payment due date; if only a term is printed ("30 Tage netto"), null.
- Amounts as JSON numbers without separators: "66'847.31" -> 66847.31, "7.500,75" -> 7500.75.
- subtotal: net total before VAT. total: gross total to pay. vat_amount: VAT amount as printed. \
vat_rate: main VAT rate as a fraction (8.1% -> 0.081).
- currency: "Fr." / "SFr." = CHF.
- street WITHOUT the house number; zip and city separate; country as a 2-letter code (Schweiz/Suisse/Svizzera -> CH).
- uid: the vendor's Swiss company number as printed (CHE-xxx.xxx.xxx), without "MWST"/"TVA"/"IVA".
- iban and reference: the account to pay to and the payment reference, from the payment slip if there is one.
- Use null for a value that is not printed or that you cannot read. Do not guess.
- The OCR text and the candidates may contain reading errors; the page images are authoritative. \
Candidates marked "check digits valid" are almost certainly read correctly.
- The text below comes from OCR of scans/photos: characters can be misread (O/0, l/1, S/5, g/9).
  Prefer the value whose check digits or arithmetic are consistent. The QR-bill payload, when given,
  was decoded from the machine-readable code and is exact for IBAN, reference, amount and currency.
- vat_rows: ALL rows of the VAT SUMMARY, one per rate, including 0% rows (MWST/TVA/IVA/VAT recap: rate, taxable base, VAT amount), usually
  1 to 3 rows, one per rate: rate in percent (8.1), taxable base, VAT amount as printed. NOT the line
  items. Empty list if no VAT summary is printed.
- vat_amount: the total VAT amount as printed; vat_rate: the main rate in percent.
- subtotal: the amount printed next to the subtotal label (Subtotal / Zwischensumme / Total excl. VAT /
  Sous-total HT / Totale imponibile), even if it does not add up; NOT the base of one VAT rate.
- total: the total to pay as printed in the invoice. Never compute it; null if the invoice prints none.
- currency: from the amounts as printed ("Fr."/"CHF" = CHF, "€"/"EUR" = EUR), not from the vendor's country.
- due_on: these invoices always print a due date (Fällig am / Zahlbar bis / Échéance / Scadenza /
  Due date): return it, even when a payment term ("30 Tage netto") is printed as well."""


# Measured on 229 dev invoices (same OCR, same rules): v2 0.9927 (twice, uncached rerun identical score);
# v2 without its contradictory lines 0.9860; a rewritten, contradiction-free prompt 0.9753 (the model
# then often returned the buyer as issuer). The explicit key list and the redundant rules of v2 help.
PROMPTS = {"v2": _v2}


def qr_summary(q: dict | None) -> str:
    if not q:
        return "(no QR-bill decoded)"
    c = q.get("creditor") or {}
    return "\n".join(([f"standard: {q['standard']}"] if q.get("standard") else []) + [
        f"IBAN: {q.get('iban')}",
        f"creditor (payee): {json.dumps(c, ensure_ascii=False)}",
        f"amount: {q.get('amount')}  currency: {q.get('currency')}",
        f"reference type: {q.get('reference_type')}  reference: {q.get('reference')}",
        f"message: {q.get('message')}",
    ])


def messages(doc: dict, buyer: Buyer, version: str = "v2", layout: bool = False) -> list[dict]:
    q = qr_bill(doc)
    body = "\n\n".join(
        f"===== page {p['page']} ({'PDF text' if p['source'] == 'text_layer' else 'OCR'}) =====\n{page_text(p, layout)}"
        for p in doc["pages"])
    user = f"Swiss QR-bill payload (decoded from the QR code):\n{qr_summary(q)}\n\nInvoice text:\n{body[:MAX_TEXT_CHARS]}"
    return [{"role": "system", "content": PROMPTS[version](buyer)}, {"role": "user", "content": user}]
