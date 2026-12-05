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
    r"net\s+amount", r"amount\s+(?:excl|before)",                          # en
    r"montant\s+(?:net|HT)", r"importo\s+netto",                          # fr/it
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


SUBTOTAL_LABEL_RE = re.compile(r"(?i)" + _alt(SUBTOTAL_LABELS))
SUBTOTAL_RE = re.compile(r"(?i)(" + _alt(SUBTOTAL_LABELS) + r")[^\d\n]{0,40}" + AMOUNT)
NUMBER_RE = re.compile(r"(?i)(?:" + _alt(NUMBER_LABELS) + r")\s*:?[ \t]+([A-Z]{0,4}[-\s]?\d[\w/\-.]*)")
VAT_ON_BASE_RE = re.compile(
    r"(?i)\b(?:" + _alt(VAT_WORDS) + r")[^\d\n]{0,12}\d{1,2}(?:[.,]\d{1,2})?\s*%[^\d\n]{0,4}"
    r"\b(?:" + _alt(BASE_PREPOSITIONS) + r")\b\s*(?:" + _alt(CURRENCY_TOKENS) + r")?\s*" + AMOUNT)
OTHER_NUMBER_RE = re.compile(r"(?i)\b(?:" + _alt(OTHER_NUMBER_LABELS) + r")[ \t]*:?[ \t]*([A-Z0-9][\w/\-.]*)")
TOTAL_LINE_RE = re.compile(r"(?i)" + _alt(TOTAL_LABELS))
TERM_RE = re.compile(r"(\d{1,3})\s*(?:" + _alt(DAY_WORDS) + r")", re.I)
RATE_RE = re.compile(r"(?<![\d.,])(\d{1,2}(?:[.,]\d{1,2})?)\s?%")

# Month names (accents stripped; OCR drops them), German, French, Italian, English.
MONTHS = {
    "januar": 1, "janvier": 1, "gennaio": 1, "january": 1, "jan": 1,
    "februar": 2, "fevrier": 2, "febbraio": 2, "february": 2, "feb": 2,
    "marz": 3, "maerz": 3, "mars": 3, "marzo": 3, "march": 3, "mar": 3,
    "april": 4, "avril": 4, "aprile": 4, "apr": 4,
    "mai": 5, "maggio": 5, "may": 5,
    "juni": 6, "juin": 6, "giugno": 6, "june": 6, "jun": 6,
    "juli": 7, "juillet": 7, "luglio": 7, "july": 7, "jul": 7,
    "august": 8, "aout": 8, "agosto": 8, "aug": 8,
    "september": 9, "septembre": 9, "settembre": 9, "sep": 9, "sept": 9,
    "oktober": 10, "octobre": 10, "ottobre": 10, "october": 10, "oct": 10, "okt": 10,
    "november": 11, "novembre": 11, "nov": 11,
    "dezember": 12, "decembre": 12, "dicembre": 12, "december": 12, "dec": 12, "dez": 12,
}

# Labels of the issue date and the due date, as printed over a header-table column (accents stripped,
# lower case). A bare "Date"/"Datum"/"Data" cell counts too: as a whole cell (not "Date de prestation") it
# headed the issue date on all 41 of the 400 labelled invoices where it held one.
ISSUE_DATE_LABELS = (
    "rechnungsdatum", "fakturadatum", "ausstellungsdatum", "belegdatum",
    "date d'emission", "date demission", "date de facture", "date de facturation", "date facture",
    "data fattura", "data emissione", "data documento", "data di emissione",
    "invoice date", "issue date", "date of issue", "issued on",
    "date", "datum", "data",
)
DUE_DATE_LABELS = (
    "fallig am", "faellig am", "falligkeit", "faelligkeit", "falligkeitsdatum", "zahlbar bis",
    "echeance", "date d'echeance", "payable jusqu'au", "a payer avant le",
    "scadenza", "data di scadenza", "scadenza pagamento", "pagabile entro",
    "due date", "due on", "pay by", "payment due", "payable by", "payable until",
)

# Legal forms OCR misreads by an accent ("Särl" for the Swiss "Sàrl"): misread -> as printed (case-sensitive).
LEGAL_FORM_MISREADS = {r"\bS[äáâå]rl\b": "Sàrl", r"\bS[ÄÁÂÅ]RL\b": "SÀRL"}

# Legal forms that close a company name (CH, DE, AT, FR, IT, LU, PT, ES, UK, US, NL, Nordics).
LEGAL_FORMS = (
    r"AG", r"GmbH", r"SA", r"S\.A\.", r"Sàrl", r"S\.à\s?r\.l\.", r"SARL", r"SAS", r"Sagl", r"S\.p\.A\.", r"SpA",
    r"S\.r\.l\.", r"Srl", r"S\.n\.c\.", r"S\.a\.s\.", r"KG", r"OHG", r"e\.K\.", r"Lda\.?", r"Ltd\.?", r"Limited",
    r"plc", r"Inc\.?", r"LLC", r"B\.V\.", r"BV", r"N\.V\.", r"NV", r"Oy", r"AB", r"A/S", r"ApS", r"S\.L\.", r"Kft\.",
    r"s\.r\.o\.", r"EURL", r"Genossenschaft",
)
LEGAL_FORM_RE = re.compile(r"(?<!\w)(?:" + _alt(LEGAL_FORMS) + r")(?![\w])")
