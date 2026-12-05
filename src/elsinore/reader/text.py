"""Perception output -> text the model reads.

A document (one JSON line of the OCR job) has pages; each page carries either the PDF text layer
(born-digital) or OCR lines [text, score, [x0, y0, x1, y1], ...] (scans, photos), plus the payloads
of any QR codes decoded on it.
"""

from __future__ import annotations

import json
from pathlib import Path

from .paymentcodes import parse_payment_code

ROW_GAP = "   "  # separates the cells of one visual row


def _rows(lines) -> list[dict]:
    """OCR boxes -> visual rows: a box joins a row when its vertical centre lies within the row's band
    (half the smaller box height)."""
    items = sorted(lines, key=lambda l: ((l[2][1] + l[2][3]) / 2, l[2][0]))
    rows = []
    for t, _s, (x0, y0, x1, y1), *_ in items:
        yc, h = (y0 + y1) / 2, max(1, y1 - y0)
        for r in rows:
            if abs(r["yc"] - yc) <= 0.5 * min(h, r["h"]):
                r["items"].append((x0, x1, t))
                r["yc"] = (r["yc"] * (len(r["items"]) - 1) + yc) / len(r["items"])
                break
        else:
            rows.append({"yc": yc, "h": h, "items": [(x0, x1, t)]})
    rows.sort(key=lambda r: r["yc"])
    for r in rows:
        r["items"].sort()
    return rows


def rows_from_lines(lines) -> list[str]:
    """Visual rows, cells left to right, separated by ROW_GAP."""
    return [ROW_GAP.join(t for _, _, t in r["items"]) for r in _rows(lines)]


MAX_LAYOUT_COLUMNS = 160


def layout_from_lines(lines) -> list[str]:
    """Visual rows with every cell at its horizontal position (like `pdftotext -layout`), so a value printed
    under its label in a table stays under it. Column = x / (page width / MAX_LAYOUT_COLUMNS)."""
    rows = _rows(lines)
    if not rows:
        return []
    width = max(x1 for r in rows for _, x1, _ in r["items"])
    scale = MAX_LAYOUT_COLUMNS / max(1, width)
    out = []
    for r in rows:
        line = ""
        for x0, _, t in r["items"]:
            col = int(x0 * scale)
            line += " " * max(1 if line else 0, col - len(line)) + t
        out.append(line.rstrip())
    return out


def page_text(page: dict, layout: bool = False) -> str:
    if page["source"] == "text_layer":
        return page["text_layer"].replace("\r", "")
    return "\n".join((layout_from_lines if layout else rows_from_lines)(page["lines"]))


def document_text(doc: dict) -> str:
    return "\n".join(page_text(p) for p in doc["pages"])


def qr_bill(doc: dict) -> dict | None:
    """The first payment code on the document (Swiss QR-bill, else EPC QR), parsed field by field, or None."""
    for p in doc["pages"]:
        for payload in p.get("qr") or []:
            q = parse_payment_code(payload)
            if q:
                return q
    return None


def load_documents(paths) -> dict[str, dict]:
    docs = {}
    for p in paths:
        with open(p, encoding="utf-8") as f:
            for line in f:
                d = json.loads(line)
                docs[d["id"]] = d
    return docs


def ocr_files(root: Path) -> list[Path]:
    return sorted(root.glob("*.jsonl"))
