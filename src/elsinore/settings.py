"""One place for everything that depends on the deployment: who the buyer is, where the data lives,
which models answer. Nothing else in the package hard-codes a company, a path or a model id.

Override with environment variables (defaults are the hackathon setup):
  ELSINORE_ROOT          repository root (data/, cache/)
  ELSINORE_DB            company records (SQLite: vendors, blacklist, paid_invoices)
  ELSINORE_BUYER         JSON file with the buyer profile (fields of Buyer)
  READER_MODEL           Apertus model that reads invoices (gateway id)
  ELSINORE_LLM_CACHE     disk cache of gateway answers (reruns replay identical answers)
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Buyer:
    """The company that receives the invoices. Its own name, address and UID are printed on every
    invoice as the customer and must never be taken for the issuer's."""

    name: str = "Elsinore Research AG"
    street: str = "Austrasse"
    house_number: str = "39"
    zip: str = "4052"
    city: str = "Basel"
    country: str = "Switzerland"
    uid: str = "CHE-030.006.295"

    @property
    def uid_digits(self) -> str:
        return re.sub(r"\D", "", self.uid)

    @property
    def address_line(self) -> str:
        return f"{self.street} {self.house_number}, {self.zip} {self.city}, {self.country}"

    @property
    def short_name(self) -> str:
        """'Elsinore Research AG' -> 'Elsinore' (how prompts refer to the buyer)."""
        return self.name.split()[0]


def _root() -> Path:
    return Path(os.environ.get("ELSINORE_ROOT", Path(__file__).resolve().parents[2]))


def _buyer() -> Buyer:
    path = os.environ.get("ELSINORE_BUYER")
    return Buyer(**json.loads(Path(path).read_text(encoding="utf-8"))) if path else Buyer()


@dataclass(frozen=True)
class Settings:
    root: Path = field(default_factory=_root)
    buyer: Buyer = field(default_factory=_buyer)
    reader_model: str = field(default_factory=lambda: os.environ.get("READER_MODEL", "apertus-v1-5-70b"))

    @property
    def data_dir(self) -> Path:
        return self.root / "data"

    @property
    def db_path(self) -> Path:
        return Path(os.environ.get("ELSINORE_DB", self.data_dir / "elsinore.sqlite"))

    @property
    def reader_cache(self) -> Path:
        return self.root / "cache" / "reader"


SETTINGS = Settings()
BUYER = SETTINGS.buyer
