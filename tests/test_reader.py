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


# ------------------------------------------------------------------ amounts
def test_total_printed_nowhere_becomes_null():
    d = draft("Total CHF 1'751.22", blank(total=1715.22))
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
    reader = Reader(llm=lambda msgs: copy.deepcopy(answer), settings=Settings(root=tmp_path), registered=[])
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
