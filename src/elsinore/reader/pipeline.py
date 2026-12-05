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
from dataclasses import dataclass, field
from typing import Callable

from invoice.apertus import normalise, parse_json

from ..settings import SETTINGS, Settings
from .prompt import SCHEMA, messages
from .rules import RULES, Draft
from .text import document_text, qr_bill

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
    def __init__(self, llm: LLM, settings: Settings = SETTINGS, registered=None, prompt_version: str = "v2"):
        self.llm, self.settings, self.prompt_version = llm, settings, prompt_version
        self.registered = registered if registered is not None else registered_companies(settings.db_path)

    @classmethod
    def from_settings(cls, settings: Settings = SETTINGS, prompt_version: str = "v2") -> "Reader":
        return cls(gateway_llm(settings.reader_model, settings.reader_cache), settings, prompt_version=prompt_version)

    def read(self, doc: dict) -> Reading:
        raw = self.llm(messages(doc, self.settings.buyer, self.prompt_version))
        if not raw:
            return Reading(doc["id"], None, raw=raw, notes=["unparsable"])
        ex, _ = normalise(raw)
        d = Draft(ex=ex, raw=raw, text=document_text(doc), qr=qr_bill(doc),
                  buyer=self.settings.buyer, registered=self.registered)
        for rule in RULES:
            rule(d)
        return Reading(doc["id"], d.ex, d.rows, raw, d.notes)
