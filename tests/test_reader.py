"""Reader unit tests: standards, grounding rules and the pipeline, offline (fake model, no data files).

    python3 -m pytest -q tests
"""

from __future__ import annotations

import copy

import pytest

from elsinore.reader import Reader
from elsinore.reader import rules as R
from elsinore.reader.amounts import is_printed, parse_amount
from elsinore.reader.identifiers import ocr_iban, printed_reference
from elsinore.settings import Buyer, Settings

IBAN = "CH9300762011623852957"            # valid (mod-97)
QRR = "210000000003139471430009017"       # valid QR reference (mod-10)
RF = "RF18539007547034"                   # valid ISO 11649 reference
BUYER = Buyer()


def blank(**over) -> dict:
    ex = {"number": "R-1", "issued_on": "2025-03-01", "due_on": "2025-03-31", "currency": "CHF",
          "issuer": {"name": "Muster AG", "uid": None,
                     "address": {"street": "Hauptstrasse", "house_number": "1", "zip": "8000", "city": "Zürich",
                                 "country": "CH"}},
          "subtotal": None, "total": None, "payment": {"iban": None, "reference": None}}
    ex.update(over)
    return ex


def draft(text: str, ex: dict | None = None, raw: dict | None = None, qr=None, registered=()) -> R.Draft:
    return R.Draft(ex=ex or blank(), raw=raw or {}, text=text, qr=qr, buyer=BUYER, registered=list(registered))


# ------------------------------------------------------------------ standards
@pytest.mark.parametrize("s, x", [("12'500.00", 12500.0), ("12’500.00", 12500.0), ("12 500,00", 12500.0),
                                  ("145.940,13", 145940.13), ("12,500.00", 12500.0), ("12'500.-", 12500.0),
                                  ("7,50", 7.5)])
def test_parse_amount(s, x):
    assert parse_amount(s) == x


def test_amount_grounding_reads_ocr_lookalikes():
    assert is_printed(1620.0, "Montant net 1'62O.00 CHF")
    assert not is_printed(1621.0, "Montant net 1'620.00 CHF")


def test_ocr_iban_only_touches_digit_positions():
    assert ocr_iban("CH93OO762011623852957") == IBAN
    assert ocr_iban("FR7O0A0O") == "FR700A0O"    # FR BBAN is alphanumeric: only the check digits change


def test_printed_reference_needs_valid_check_digits():
    assert printed_reference(f"Referenz {QRR[:2]} {QRR[2:7]} {QRR[7:12]} {QRR[12:17]} {QRR[17:22]} {QRR[22:]}") == QRR
    assert printed_reference("Referenz 21 00000 00003 13947 14300 09018") is None


def test_reference_wrapped_across_lines():
    assert printed_reference("Causale: RF71 0352 4150\n6555\nIVA: CHE") == "RF71035241506555"
    assert printed_reference("Payment reference: RF60 1976   31000\n9134 2431   Registered office:") == "RF60197691342431"
    assert printed_reference("Causale: RF71 0352 4150\n6556") is None          # check digits fail


def test_epc_qr_code_is_decoded():
    from elsinore.reader.paymentcodes import parse_payment_code
    q = parse_payment_code("BCD\n002\n1\nSCT\nFZEHLUBV\nSyrdall Talent S.A.\nLU239427812339470342\nEUR131664.32\n\n"
                           "RF60197691342431\n")
    assert (q["iban"], q["amount"], q["currency"], q["reference"]) == ("LU239427812339470342", "131664.32", "EUR",
                                                                        "RF60197691342431")


# ------------------------------------------------------------------ identifiers
def test_reference_must_be_structured():
    d = draft("", blank(payment={"iban": None, "reference": "Fattura 2025-0001"}))
    R.structured_reference(d)
    assert d.ex["payment"]["reference"] is None and d.notes


def test_uid_is_printed_and_never_the_buyers_own():
    text = f"Kunde: {BUYER.name}, MWST {BUYER.uid}\nLieferant Muster AG, UID CHE-116.281.710 MWST"
    d = draft(text, blank(issuer={**blank()["issuer"], "uid": BUYER.uid}))
    R.swiss_uid(d)
    assert d.ex["issuer"]["uid"] == "CHE-116.281.710"


def test_uid_not_printed_is_dropped():
    d = draft("no enterprise number here", blank(issuer={**blank()["issuer"], "uid": "CHE-123.456.789"}))
    R.swiss_uid(d)
    assert d.ex["issuer"]["uid"] is None


def test_ocr_cut_uid_completed_only_with_matching_name():
    text = "Muster AG  CHE-11628.710 MWST"
    d = draft(text, registered=[("CHE-116.281.710", "Muster AG"), ("CHE-116.281.711", "Other GmbH")])
    R.completed_uid(d)
    assert d.ex["issuer"]["uid"] == "CHE-116.281.710"
    d = draft(text, registered=[("CHE-116.281.710", "Completely Different SA")])
    R.completed_uid(d)
    assert d.ex["issuer"]["uid"] is None


def test_iban_ocr_misread_replaced_by_printed_valid_iban():
    d = draft("IBAN CH93 OO76 2011 6238 5295 7", blank(payment={"iban": "CH9300762011623852951", "reference": None}))
    R.printed_iban(d)
    assert d.ex["payment"]["iban"] == IBAN


def test_number_after_label_in_each_language():
    for text in ("Beleg-Nr.   2025-0039", "Réf. facture   0021/2026", "Fattura n. 77/2025", "Invoice No: INV-9"):
        d = draft(text, blank(number=None))
        R.number_after_label(d)
        assert d.ex["number"] is not None, text


def test_order_number_is_not_the_invoice_number():
    layout = "   PO NUMBER          PO-474219            Elsinore Research AG\n   Invoice\n   Your order   ORD-113717"
    assert R.is_other_number("PO-474219", layout) and R.is_other_number("ORD-113717", layout)
    assert not R.is_other_number("2025-0001", "Rechnung Nr. 2025-0001\nAuftrag 2025-0001")
    assert not R.is_other_number("0021/2025", "Faktura-Nr.   Kundennummer   Auftrags-Nr.\n0021/2025")


# ------------------------------------------------------------------ amounts
def test_total_printed_nowhere_becomes_null():
    d = draft("Montant net 1'751.22", blank(total=1715.22))       # no total line: nothing to take
    R.printed_total(d)
    assert d.ex["total"] is None
    d = draft("Total 1'751.22\nTotal à payer 1'890.00", blank(total=1715.22))   # two different totals
    R.printed_total(d)
    assert d.ex["total"] is None


def test_total_printed_nowhere_takes_the_one_amount_on_a_total_line():
    # the model computed subtotal + VAT; the invoice prints a (wrong) total equal to the net amount
    text = "Net amount 71'549.90\nVAT 8.1% 71'549.90 5'795.54\nTotal incl. VAT 71'549.90 Fr."
    d = draft(text, blank(subtotal=71549.9, total=77345.44), raw={"vat_amount": 5795.54})
    R.printed_total(d)
    assert d.ex["total"] == 71549.9
    d = draft("Total 1'751.22", blank(total=1715.22))              # the model misread the printed total
    R.printed_total(d)
    assert d.ex["total"] == 1751.22


def test_a_date_on_a_total_line_is_not_a_total():
    d = draft("À PAYER AVANT LE   18.07.2024   Suisse\nMONTANT TVA   322.79", blank(total=4307.79),
              raw={"vat_amount": 322.79})
    R.printed_total(d)
    assert d.ex["total"] is None


def test_total_equal_to_subtotal_must_be_printed_as_total():
    d = draft("Dettaglio IVA   Imponibile   12 735.00\n0%   12 735.00   0.00", blank(subtotal=12735.0, total=12735.0))
    R.total_not_the_subtotal(d)
    assert d.ex["total"] is None
    d = draft("Imponibile   5 300.00\nIVA 0%   0.00\nTotale fattura   5 300.00", blank(subtotal=5300.0, total=5300.0))
    R.total_not_the_subtotal(d)
    assert d.ex["total"] == 5300.0


def test_vat_column_slip():
    text = "Subtotal   2'523.77\nVAT at 8.1 % on 31'157.63\nInvoice total   33'681.40 Fr."
    d = draft(text, blank(subtotal=2523.77, total=33681.40))
    R.vat_column_slip(d)
    assert d.ex["subtotal"] == 31157.63 and d.rows == [{"rate_percent": 8.1, "base": 31157.63, "amount": 2523.77}]


def test_wrong_printed_subtotal_is_kept():
    text = "SUBTOTAL   650.00\nVAT AT 8.10% ON 11'150.00   903.15\nTOTAL   12'053.15"
    d = draft(text, blank(subtotal=650.0, total=12053.15))
    R.vat_column_slip(d)
    assert d.ex["subtotal"] == 650.0


def test_vat_reconciled_from_printed_numbers():
    text = "MwSt. %  Netto  MwSt.-Betrag\n8.1 %   2'019.28   163.56\nTotalbetrag CHF 2'182.84"
    d = draft(text, blank(subtotal=2019.28, total=2182.84))
    d.rows = [{"rate_percent": 8.1, "base": 2019.28, "amount": 263.56}]      # misread VAT amount
    R.reconciled_vat(d)
    assert d.rows == [{"rate_percent": 8.1, "base": 2019.28, "amount": 163.56}]


def test_misprinted_vat_is_not_reconciled_away():
    text = "8.1 %   2'019.28   173.56\nTotalbetrag CHF 2'192.84"           # VAT printed wrong (8.6%)
    d = draft(text, blank(subtotal=2019.28, total=2192.84))
    d.rows = [{"rate_percent": 8.1, "base": 2019.28, "amount": 173.56}]
    before = copy.deepcopy(d.rows)
    R.reconciled_vat(d)
    assert d.rows == before


# ------------------------------------------------------------------ address
def test_city_printed_typo_wins_ocr_misread_does_not():
    typo = "CH-8048 Zürch\nZürch, 21.04.24\nCH-8048 Zürch"
    d = draft(typo, blank(issuer={**blank()["issuer"], "address": {**blank()["issuer"]["address"], "zip": "8048"}}))
    R.city_as_printed(d)
    assert d.ex["issuer"]["address"]["city"] == "Zürch"
    misread = "CH-6600 Locamo\nCH-6600 Locarno\nCH-6600 Locamno"
    a = {**blank()["issuer"]["address"], "zip": "6600", "city": "Locarno"}
    d = draft(misread, blank(issuer={**blank()["issuer"], "address": a}))
    R.city_as_printed(d)
    assert d.ex["issuer"]["address"]["city"] == "Locarno"


# ------------------------------------------------------------------ pipeline
def test_reader_end_to_end_with_fake_model(tmp_path):
    doc = {"id": "doc-1", "pages": [{"page": 1, "source": "text_layer", "qr": [], "text_layer": (
        "Muster AG, Hauptstrasse 1, 8000 Zürich\nUID CHE-116.281.710 MWST\nRechnung Nr. R-1\n"
        f"Total CHF 108.10\nIBAN CH93 0076 2011 6238 5295 7\nReferenz {RF}")}]}
    answer = {**blank(total=108.10, subtotal=100.0), "issuer": {**blank()["issuer"], "uid": "CHE-116.281.710"},
              "payment": {"iban": "CH93 0076 2011 6238 5295 7", "reference": RF},
              "vat_amount": 8.1, "vat_rate": 8.1, "vat_rows": []}
    reader = Reader(llm=lambda msgs: copy.deepcopy(answer), settings=Settings(root=tmp_path), registered=[], two_views=False)
    r = reader.read(doc)
    assert r.extraction["payment"] == {"iban": IBAN, "reference": RF}
    assert r.extraction["issuer"]["uid"] == "CHE-116.281.710"
    assert r.vat_rows == [{"rate_percent": 8.1, "base": 100.0, "amount": 8.1}]


def test_prompt_names_the_configured_buyer():
    from elsinore.reader.prompt import messages
    other = Buyer(name="Acme Holding AG", street="Seestrasse", house_number="5", zip="6300", city="Zug",
                  uid="CHE-111.222.333")
    doc = {"id": "x", "pages": [{"page": 1, "source": "text_layer", "text_layer": "", "qr": []}]}
    system = messages(doc, other)[0]["content"]
    assert "Acme Holding AG" in system and "CHE-111.222.333" in system and "Elsinore" not in system


def test_layout_view_keeps_values_under_labels():
    from elsinore.reader.text import layout_from_lines
    lines = [["NUMÉRO DE FACTURE", 1, [100, 100, 500, 130]], ["ÉCHÉANCE", 1, [900, 100, 1100, 130]],
             ["2024-0013", 1, [100, 150, 300, 180]], ["29.09.2024", 1, [900, 150, 1100, 180]]]
    top, below = layout_from_lines(lines)
    assert top.index("ÉCHÉANCE") == below.index("29.09.2024")


def test_number_comes_from_the_layout_view(tmp_path):
    lines = [["Rechnung", 1, [0, 0, 100, 20]], ["Nr. 7", 1, [2000, 0, 2100, 20]]]
    doc = {"id": "d", "pages": [{"page": 1, "source": "ocr", "qr": [], "lines": lines}]}

    def llm(msgs):  # answers differently per view: rows view joins the cells with ROW_GAP
        row_view = "Rechnung   Nr. 7" in msgs[1]["content"]
        return {**blank(number="LOGO" if row_view else "7"), "vat_rows": [], "vat_amount": None, "vat_rate": None}

    r = Reader(llm=llm, settings=Settings(root=tmp_path), registered=[]).read(doc)
    assert r.extraction["number"] == "7" and any("layout view" in n for n in r.notes)


def test_wrapped_reference_continued_in_a_cell_of_the_next_row():
    text = "6987 Caslano   regazzoni.ch   Causale: RF58 0852\nWeb www.ruffoni-   3495 0993\nregazzoni.ch"
    assert printed_reference(text) == "RF58085234950993"


def test_glued_invoice_number_label_is_stripped():
    ex = blank()
    ex["number"] = "INV0ICEN0.2025-0027"
    d = draft("INV0ICEN0.2025-0027· PAY BY 11.06.25", ex)
    R.glued_number_label(d)
    assert d.ex["number"] == "2025-0027"
    ex = blank()
    ex["number"] = "INV-2025-001"                   # a prefix that is part of the number stays
    d = draft("Invoice No. INV-2025-001", ex)
    R.glued_number_label(d)
    assert d.ex["number"] == "INV-2025-001"


def test_date_under_its_label_in_a_header_table():
    from elsinore.reader.geometry import dates_under_labels
    page = {"source": "ocr", "lines": [
        ["ÉCHÉANCE", 0.99, [2117, 1319, 2310, 1374]],
        ["DATE D'ÉMISSION", 0.99, [1745, 1329, 2055, 1388]],
        ["03.02.2026", 0.99, [2117, 1368, 2293, 1418]],
        ["20.01.2026", 0.99, [1751, 1380, 1923, 1430]],
        ["31.12.2025", 0.99, [1422, 1391, 1596, 1443]],
        ["Date of issue", 0.99, [423, 1497, 659, 1554]],
        ["Due date 02.01.2025", 0.99, [494, 1542, 873, 1612]],   # another label with its value: not a value
    ]}
    assert dates_under_labels({"pages": [page]}) == {"issued_on": "2026-01-20", "due_on": "2026-02-03"}


def test_legal_form_misread_by_an_accent():
    ex = blank()
    ex["issuer"]["name"] = "Ruchet Precision Särl"
    d = draft("", ex)
    R.legal_form(d)
    assert d.ex["issuer"]["name"] == "Ruchet Precision Sàrl"


def test_city_cut_off_at_the_page_edge_does_not_vote():
    ex = blank()
    ex["issuer"]["address"].update(zip="2300", city="La Chaux-de-Fonds")
    d = draft("2300 La Chaux-de-Fonds\nRue du Simplon 26 CH-2300 La Chaux-de-Fon\nRue du Simplon 26 CH-2300 La Chaux-de-Fon", ex)
    R.city_as_printed(d)
    assert d.ex["issuer"]["address"]["city"] == "La Chaux-de-Fonds"


def test_iban_made_from_the_reference_is_not_grounded():
    ex = blank()
    ex["payment"]["iban"] = "CH47794360804607"
    d = draft("Ref.-Nr.: RF34 7943 6080 4607", ex)
    R.iban_grounded(d)
    assert d.ex["payment"]["iban"] is None
    ex = blank()
    ex["payment"]["iban"] = "CH9300762011623852957"
    d = draft("IBAN CH93 0076 2O11 6238 5295 7", ex)     # printed, one OCR misread
    R.iban_grounded(d)
    assert d.ex["payment"]["iban"] == "CH9300762011623852957"


def test_uid_digits_inside_a_payment_reference_are_not_a_printed_uid():
    ex = blank()
    ex["issuer"]["uid"] = "CHE-106.800.157"
    d = draft("CH-6460 Altdorf UR   10 68001 57907 46220 53765 80302", ex)
    R.swiss_uid(d)
    assert d.ex["issuer"]["uid"] is None


def test_zip_printed_before_the_city():
    ex = blank()
    ex["issuer"]["address"].update(zip=None, city="Luxemburg")
    d = draft("EM   2163 Luxemburg   Internet www.engineering-muller.com", ex)
    R.zip_before_city(d)
    assert d.ex["issuer"]["address"]["zip"] == "2163"


def test_iban_read_as_a_vat_number_is_replaced_by_the_printed_iban():
    ex = blank()
    ex["payment"]["iban"] = "IT17400050914"
    d = draft("E-mail   IT37H9320287526839284227463   CHE-130.686.112 IVA   IT17400050914", ex)
    R.the_printed_iban(d)
    assert d.ex["payment"]["iban"] == "IT37H9320287526839284227463"


def test_name_completed_with_its_printed_legal_form():
    ex = blank()
    ex["issuer"]["name"] = "Telecom Bianchi"
    d = draft("Telecom Bianchi\nTelecom Bianchi S.p.A.   Tel. +39 02 97728094", ex)
    R.name_with_legal_form(d)
    assert d.ex["issuer"]["name"] == "Telecom Bianchi S.p.A."


def test_two_line_labels_with_values_to_their_right():
    from elsinore.reader.geometry import dates_under_labels
    page = {"source": "ocr", "lines": [
        ["DATA", 0.99, [1353, 1297, 1490, 1349]], ["11 maggio 2025", 0.99, [1801, 1330, 2145, 1395]],
        ["EMISSIONE", 0.99, [1355, 1365, 1634, 1419]], ["DATA DI", 0.99, [1355, 1446, 1561, 1497]],
        ["10 giugno 2025", 0.99, [1798, 1478, 2132, 1545]], ["SCADENZA", 0.99, [1352, 1515, 1619, 1569]],
    ]}
    assert dates_under_labels({"pages": [page]}) == {"issued_on": "2025-05-11", "due_on": "2025-06-10"}


def test_irish_bank_code_letters_misread_as_digits():
    assert ocr_iban("IE86V0BD85218108399310") == "IE86VOBD85218108399310"


def test_a_number_without_digits_is_a_label():
    ex = blank()
    ex["number"] = "NUMERO FATTURA"
    d = draft("NUMERO FATTURA", ex)
    R.number_has_a_digit(d)
    assert d.ex["number"] is None


def test_a_word_ending_in_a_look_alike_does_not_join_the_amount():
    assert is_printed(233.5, "VAT 17,50\nTotal 233,50 €")
    assert not is_printed(1233.5, "VAT 17,50\nTotal 233,50 €")
    assert is_printed(10500.0, "Betrag 1O'5OO.00")


def test_reference_does_not_run_into_the_next_line():
    assert printed_reference("RÉF. DE PAIEMENT: RF88 4405 3299 9789\nMerci") == "RF88440532999789"


def test_net_total_is_not_a_total_line():
    assert not R.is_total_line("VAT % Taxable amount   Net total   35.234,00")
    assert R.is_total_line("Total 233,50 €")
    assert R.is_total_line("Totale fattura EUR 12'735.00")


def test_subtotal_printed_nowhere_is_the_printed_sum_of_bases():
    ex = blank()
    ex.update(subtotal=178179.42, total=198017.58)
    d = draft("Net amount   183'180.-\n8.1%   183'180.-   14'837.58\nTotal incl. VAT   198'017.58", ex)
    d.rows = [{"rate_percent": 8.1, "base": 183180.0, "amount": 14837.58}]
    R.printed_subtotal(d)
    assert d.ex["subtotal"] == 183180.0


def test_name_copied_across_two_cells():
    ex = blank()
    ex["issuer"]["name"] = "IJ   Industrieservice Jacoby S.à r.l."
    ex["issuer"]["address"]["house_number"] = "46\n"
    d = draft("IJ   Industrieservice Jacoby S.à r.l.   Mail rechnungen@x.lu", ex)
    R.name_in_one_cell(d)
    R.text_values_trimmed(d)
    assert d.ex["issuer"]["name"] == "Industrieservice Jacoby S.à r.l."
    assert d.ex["issuer"]["address"]["house_number"] == "46"


def test_subtotal_that_is_the_vat_amount():
    ex = blank()
    ex.update(subtotal=6069.64, total=81003.44)
    d = draft("VAT summary   Net total   6'069.64\n8.1%   74'933.80   6'069.64   Invoice total   Fr. 81'003.44", ex)
    d.rows = [{"rate_percent": 8.1, "base": 74933.8, "amount": 6069.64}]
    R.subtotal_not_the_vat(d)
    assert d.ex["subtotal"] == 74933.8


def test_slashed_zero_uid_restored_on_scans_only():
    ex = blank(); ex["issuer"]["uid"] = "CHE-835.838.541"
    d = draft("UID-Nr.: CHE-835.838.541 MNST", ex); d.scanned = True
    R.slashed_zero_uid(d)
    assert d.ex["issuer"]["uid"] == "CHE-035.838.541"
    ex = blank(); ex["issuer"]["uid"] = "CHE-835.838.541"
    d = draft("UID: CHE-835.838.541", ex)            # text layer: printed exactly, a fault stays
    R.slashed_zero_uid(d)
    assert d.ex["issuer"]["uid"] == "CHE-835.838.541"


def test_slashed_zero_uid_keeps_misprint_of_registered_uid():
    ex = blank(); ex["issuer"]["uid"] = "CHE-835.838.541"
    d = draft("UID: CHE-835.838.541", ex, registered=[("CHE-835.838.542", "Known AG")]); d.scanned = True
    R.slashed_zero_uid(d)
    assert d.ex["issuer"]["uid"] == "CHE-835.838.541"


def test_dateline_is_the_issue_date():
    ex = blank(); ex["issuer"]["address"]["city"] = "Moutier"; ex["issued_on"] = "2026-03-22"
    d = draft("DATE OF SUPPLY   22.03.2026\nMoutier, 01.04.2026\nDUE DATE: 01.05.2026", ex)
    R.dated_at_place(d)
    assert d.ex["issued_on"] == "2026-04-01"
