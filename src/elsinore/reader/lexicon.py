"""Every language-dependent word the Reader's code looks for, in one place (German, French, Italian,
English). Adding a language or a label variant means adding a word here, nothing else.

The words are regex fragments (case-insensitive unless noted). Order matters only where a longer
label must be tried before its prefix.
"""

from __future__ import annotations

import re

from .amounts import AMOUNT

# Labels of the net amount before VAT ("subtotal").
SUBTOTAL_LABELS = (
    r"sub\s?-?total",                                                     # en
    r"zwischensumme", r"nettobetrag",                                     # de
    r"total\s+(?:excl|exkl|hors|net|before|ohne|senza|imponibile|ht)",    # en/de/fr/it "total excl. VAT"
    r"sous-total",                                                        # fr
    r"totale\s+imponibile", r"imponibile\s+totale",                       # it
    r"netto\s?total", r"net\s+total",                                     # de/en
    r"totale?\s+(?:netto|escl)",                                          # it
    r"imponibile",                                                        # it (bare)
)

# Labels of the invoice's own number (not order, delivery note, customer or PO numbers).
NUMBER_LABELS = (
    r"Rechnungs?[- ]?(?:Nr|Nummer)\.?", r"Beleg[- ]?Nr\.?",                              # de
    r"R[ée]f\.?\s+facture", r"N[°o]\.?\s+(?:de\s+)?facture", r"Facture\s+(?:N[°o]\.?|Nr\.?)",  # fr
    r"Fattura\s+(?:N[°o.]?|Nr\.?|numero)", r"Numero\s+fattura", r"N\.\s+fattura",        # it
    r"Invoice\s+(?:No\.?|Number|Nr\.?|#)",                                               # en
)

# Labels of OTHER numbers an invoice prints, which are never the invoice number.
OTHER_NUMBER_LABELS = (
    r"PO(?:\s+number|\s+no\.?|\s*#)?", r"(?:your\s+)?order(?:\s+no\.?|\s+number)?", r"delivery\s+(?:note|no\.?)",
    r"client\s+id", r"customer\s+(?:no\.?|number|id)",                                           # en
    r"Bestell(?:ung|-?Nr\.?|nummer)", r"Auftrags?-?(?:Nr\.?|nummer)?", r"Lieferschein(?:-?Nr\.?)?",
    r"Kunden-?(?:Nr\.?|nummer)",                                                                # de
    r"(?:N[°o]\s+de\s+)?commande", r"BL\s*n[°o*]?", r"N[°o]\s+client",                          # fr
    r"(?:N\.\s+)?ordine", r"DDT", r"(?:codice\s+)?cliente",                                     # it
)

# Labels of the gross amount to pay ("total").
TOTAL_LABELS = (
    r"total", r"totale", r"gesamt", r"betrag", r"summe", r"endbetrag", r"zu\s+zahlen",   # en/de/it
    r"montant", r"[àa]\s+payer", r"\bTTC\b",                                           # fr
    r"importo", r"da\s+pagare",                                                         # it
    r"amount\s+due", r"balance\s+due", r"payable",                                     # en
)

# Names of VAT, and the prepositions of "VAT 8.1 % on 31'157.63" (en on, de auf/von, fr sur/de, it su/di).
VAT_WORDS = (r"VAT", r"MwSt\.?", r"MWST", r"TVA", r"IVA", r"USt\.?")
BASE_PREPOSITIONS = ("on", "auf", "sur", "su", "di", "von", "de")
CURRENCY_TOKENS = (r"CHF", r"EUR", r"Fr\.", r"€")

# A payment term in days ("30 Tage netto", "30 jours", "30 giorni", "30 days").
DAY_WORDS = ("Tage", "Tagen", "jours", "giorni", "days")

# How each currency is printed (case-sensitive).
CURRENCY_MARKS = {"CHF": r"\bCHF\b|\bS?Fr\.", "EUR": r"\bEUR\b|€"}


def _alt(words) -> str:
    return "|".join(words)


SUBTOTAL_RE = re.compile(r"(?i)(" + _alt(SUBTOTAL_LABELS) + r")[^\d\n]{0,40}" + AMOUNT)
NUMBER_RE = re.compile(r"(?i)(?:" + _alt(NUMBER_LABELS) + r")\s*:?[ \t]+([A-Z]{0,4}[-\s]?\d[\w/\-.]*)")
VAT_ON_BASE_RE = re.compile(
    r"(?i)\b(?:" + _alt(VAT_WORDS) + r")[^\d\n]{0,12}\d{1,2}(?:[.,]\d{1,2})?\s*%[^\d\n]{0,4}"
    r"\b(?:" + _alt(BASE_PREPOSITIONS) + r")\b\s*(?:" + _alt(CURRENCY_TOKENS) + r")?\s*" + AMOUNT)
OTHER_NUMBER_RE = re.compile(r"(?i)\b(?:" + _alt(OTHER_NUMBER_LABELS) + r")[ \t]*:?[ \t]*([A-Z0-9][\w/\-.]*)")
TOTAL_LINE_RE = re.compile(r"(?i)" + _alt(TOTAL_LABELS))
TERM_RE = re.compile(r"(\d{1,3})\s*(?:" + _alt(DAY_WORDS) + r")", re.I)
RATE_RE = re.compile(r"(?<![\d.,])(\d{1,2}(?:[.,]\d{1,2})?)\s?%")
