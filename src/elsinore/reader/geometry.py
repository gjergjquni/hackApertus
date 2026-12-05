"""Header tables read by position: a date printed directly under its label.

Invoices often print a row of labels ("Issue date   Pay by") over a row of values. OCR returns
each cell as a box, so the value of a label is the date whose box sits right below it and overlaps
it horizontally; text order alone (which the language model reads) loses that pairing.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date

from .lexicon import DUE_DATE_LABELS, ISSUE_DATE_LABELS, MONTHS

_LABELS = {"issued_on": ISSUE_DATE_LABELS, "due_on": DUE_DATE_LABELS}
MAX_GAP = 1.5      # the value's top lies within this many label heights below the label's bottom
MIN_OVERLAP = 0.3  # share of the narrower box the two boxes overlap horizontally


def fold(s: str) -> str:
    """Lower case, accents dropped ("ÉCHÉANCE" -> "echeance")."""
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c)).lower()


def _iso(y: int, m: int, d: int) -> str | None:
    try:
        return date(y, m, d).isoformat()
    except ValueError:
        return None


def dates_in(text: str) -> list[str]:
    """Every date written in the text, ISO formatted: 2025-07-29, 29.07.2025, 29/07/2025,
    29 July 2025, 1. Oktober 2025, July 29, 2025."""
    t, out = fold(text), []
    for m in re.finditer(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b", t):
        out.append(_iso(int(m[1]), int(m[2]), int(m[3])))
    for m in re.finditer(r"\b(\d{1,2})\s?[./]\s?(\d{1,2})\s?[./]\s?(\d{4})\b", t):
        out.append(_iso(int(m[3]), int(m[2]), int(m[1])))
    for m in re.finditer(r"\b(\d{1,2})\.?\s+([a-z]{3,10})\.?\s+(\d{4})\b", t):
        if m[2] in MONTHS:
            out.append(_iso(int(m[3]), MONTHS[m[2]], int(m[1])))
    for m in re.finditer(r"\b([a-z]{3,10})\.?\s+(\d{1,2}),?\s+(\d{4})\b", t):
        if m[1] in MONTHS:
            out.append(_iso(int(m[3]), MONTHS[m[1]], int(m[2])))
    return [d for d in out if d]


_DATE_TEXT = re.compile(r"\d{4}-\d{1,2}-\d{1,2}|\d{1,2}\s?[./]\s?\d{1,2}\s?[./]\s?\d{4}"
                        r"|\d{1,2}\.?\s+[a-z]{3,10}\.?,?\s+\d{4}|[a-z]{3,10}\.?\s+\d{1,2},?\s+\d{4}")


def bare_date(cell: str) -> str | None:
    """The date a cell holds when it holds nothing else ("29.07.2025"; not "Due date 02.01.2025",
    which is another label with its own value)."""
    ds = dates_in(cell)
    if len(set(ds)) != 1 or re.search(r"[a-z]{2,}", _DATE_TEXT.sub("", fold(cell))):
        return None
    return ds[0]


def _is_label(cell: str, labels) -> bool:
    c = re.sub(r"[\s:]+$", "", fold(cell)).strip()
    return any(c == lab or c == lab.replace("'", " ") for lab in labels)


def _overlap(a, b) -> float:
    inter = min(a[2], b[2]) - max(a[0], b[0])
    return inter / max(1, min(a[2] - a[0], b[2] - b[0]))


def _union(a, b):
    return [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]


def _label_boxes(boxes, labels):
    """Boxes that are a label, alone or with the box right under it ("DATA DI" / "SCADENZA"):
    (box of the label, box of its last line)."""
    for t, b in boxes:
        if _is_label(t, labels):
            yield b, b
        h = b[3] - b[1]
        for t2, b2 in boxes:
            if b2 is not b and 0 <= b2[1] - b[3] + 0.3 * h <= 0.8 * h and _overlap(b, b2) >= 0.5 \
                    and _is_label(t + " " + t2, labels):
                yield _union(b, b2), b2


def _value_of(label, last, boxes) -> str | None:
    """The bare date printed right under the label (a header table) or, failing that, to its right with
    its middle within the label's height (a key-value block; a two-line label's value sits between
    the lines)."""
    h = last[3] - last[1]
    below = [(b[1], t) for t, b in boxes
             if (b[1] + b[3]) / 2 > (label[1] + label[3]) / 2 + 0.5 * h and b[1] - label[3] <= MAX_GAP * h
             and _overlap(label, b) >= MIN_OVERLAP]
    d = bare_date(min(below)[1]) if below else None
    if d:
        return d
    right = [(b[0], t) for t, b in boxes
             if b[0] >= label[2] - 0.2 * h and label[1] <= (b[1] + b[3]) / 2 <= label[3]]
    return bare_date(min(right)[1]) if right else None


def dates_under_labels(doc: dict, labels_by_field: dict | None = None) -> dict[str, str]:
    """{"issued_on": ..., "due_on": ...} for each field whose label boxes have exactly one distinct date
    printed beside or right under them; fields without such a label are absent."""
    labels_by_field = labels_by_field or _LABELS
    found: dict[str, set] = {f: set() for f in labels_by_field}
    for page in doc["pages"]:
        boxes = [(t, b) for t, _s, b, *_ in page.get("lines") or []] if page["source"] != "text_layer" else []
        for field, labels in labels_by_field.items():
            for label, last in _label_boxes(boxes, labels):
                d = _value_of(label, last, boxes)
                if d:
                    found[field].add(d)
    return {f: v.pop() for f, v in found.items() if len(v) == 1}
