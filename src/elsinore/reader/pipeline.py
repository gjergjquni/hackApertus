"""Reader: one invoice document (perception output) -> extraction + VAT rows + audit trail.

    reader = Reader.from_settings()
    reading = reader.read(doc)          # doc: one line of the OCR job output

Steps: build the evidence (page texts + QR-bill payload) -> Apertus answers under a strict JSON
schema -> the answer is coerced into the competition schema -> grounding rules (rules.RULES).
The language model is injected (any callable messages -> dict), so the rules are testable offline.
"""

from __future__ import annotations

import os
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Callable

from invoice.apertus import normalise, parse_json

from ..settings import SETTINGS, Settings
from .prompt import SCHEMA, messages
from .geometry import dates_under_labels
from .rules import RULES, Draft, is_other_number
from .text import document_text, page_text, qr_bill

LLM = Callable[[list[dict]], "dict | None"]


@dataclass
class Reading:
    id: str
    extraction: dict | None
    vat_rows: list = field(default_factory=list)
    raw: dict | None = None
    notes: list = field(default_factory=list)


def gateway_llm(model: str, cache_dir) -> LLM:
    """Apertus on the OpenAI-compatible gateway, strict JSON schema, temperature 0, disk-cached."""
    os.environ.setdefault("ELSINORE_LLM_CACHE", str(cache_dir))
    from ..gateway import chat, content  # reads the cache location at import

    def ask(msgs):
        return parse_json(content(chat(model, msgs, schema=SCHEMA, max_tokens=1500, timeout=240)))
    return ask


def registered_companies(db_path) -> list[tuple[str, str]]:
    """(uid, name) of every company in the records: vendor master and blacklist."""
    with sqlite3.connect(f"file:{db_path}?mode=ro", uri=True) as db:
        return db.execute("SELECT uid, name FROM vendors UNION SELECT uid, name FROM blacklist").fetchall()


class Reader:
    """Reads each invoice in two views of the same OCR (born-digital pages are the same in both):

    * rows: cells of a visual row joined left to right; the base reading of every field.
    * layout: cells at their horizontal position, so a value stays under its label. It wins for the
      invoice number, which sits in header tables (label above value). On 240 dev invoices it was right on
      every number the views disagreed on (3/3), and the row view on every issue date (8/0).
    """

    def __init__(self, llm: LLM, settings: Settings = SETTINGS, registered=None, prompt_version: str = "v2",
                 two_views: bool = True):
        self.llm, self.settings, self.prompt_version, self.two_views = llm, settings, prompt_version, two_views
        self.registered = registered if registered is not None else registered_companies(settings.db_path)

    @classmethod
    def from_settings(cls, settings: Settings = SETTINGS, prompt_version: str = "v2", two_views: bool = True) -> "Reader":
        return cls(gateway_llm(settings.reader_model, settings.reader_cache), settings, prompt_version=prompt_version,
                   two_views=two_views)

    def read_view(self, doc: dict, layout: bool) -> Reading:
        raw = self.llm(messages(doc, self.settings.buyer, self.prompt_version, layout))
        if not raw:
            return Reading(doc["id"], None, raw=raw, notes=["unparsable"])
        ex, _ = normalise(raw)
        d = Draft(ex=ex, raw=raw, text=document_text(doc), qr=qr_bill(doc),
                  buyer=self.settings.buyer, registered=self.registered, dates_by_position=dates_under_labels(doc),
                  scanned=any(p["source"] != "text_layer" for p in doc["pages"]))
        for rule in RULES:
            rule(d)
        return Reading(doc["id"], d.ex, d.rows, raw, d.notes)

    def read(self, doc: dict) -> Reading:
        has_ocr = any(p["source"] != "text_layer" for p in doc["pages"])
        if not (self.two_views and has_ocr):
            return self.read_view(doc, layout=False)
        # the two views are independent model calls: ask both at once (latency of one call, not two)
        with ThreadPoolExecutor(max_workers=2) as pool:
            base_f, lay_f = pool.submit(self.read_view, doc, False), pool.submit(self.read_view, doc, True)
            base, lay = base_f.result(), lay_f.result()
        if not base.extraction:
            return base
        n = lay.extraction.get("number") if lay.extraction else None
        if n and is_other_number(n, "\n".join(page_text(p, layout=True) for p in doc["pages"])):
            base.notes.append(f"layout view's number {n!r} is printed as an order/delivery/customer number: ignored")
            return base
        if lay.extraction and n != base.extraction.get("number"):
            base.notes.append(f"number {base.extraction.get('number')!r} -> {lay.extraction.get('number')!r} "
                              "(layout view: value under its label)")
            base.extraction["number"] = lay.extraction.get("number")
        return base
