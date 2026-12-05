"""Perception output -> text the model reads.

A document (one JSON line of the OCR job) has pages; each page carries either the PDF text layer
(born-digital) or OCR lines [text, score, [x0, y0, x1, y1], ...] (scans, photos), plus the payloads
of any QR codes decoded on it.
"""

from __future__ import annotations

import json
from pathlib import Path

from invoice.qrbill import parse as parse_qr

ROW_GAP = "   "  # separates the cells of one visual row


def rows_from_lines(lines) -> list[str]:
    """OCR boxes -> visual rows: a box joins a row when its vertical centre lies within the row's band
    (half the smaller box height); cells are ordered left to right."""
    items = sorted(lines, key=lambda l: ((l[2][1] + l[2][3]) / 2, l[2][0]))
    rows = []
    for t, _s, (x0, y0, x1, y1), *_ in items:
        yc, h = (y0 + y1) / 2, max(1, y1 - y0)
        for r in rows:
            if abs(r["yc"] - yc) <= 0.5 * min(h, r["h"]):
                r["items"].append((x0, t))
                r["yc"] = (r["yc"] * (len(r["items"]) - 1) + yc) / len(r["items"])
                break
        else:
            rows.append({"yc": yc, "h": h, "items": [(x0, t)]})
    rows.sort(key=lambda r: r["yc"])
    return [ROW_GAP.join(t for _, t in sorted(r["items"])) for r in rows]


def page_text(page: dict) -> str:
    if page["source"] == "text_layer":
        return page["text_layer"].replace("\r", "")
    return "\n".join(rows_from_lines(page["lines"]))


def document_text(doc: dict) -> str:
    return "\n".join(page_text(p) for p in doc["pages"])


def qr_bill(doc: dict) -> dict | None:
    """The first Swiss QR-bill payload on the document, parsed field by field (SIX implementation
    guidelines), or None."""
    for p in doc["pages"]:
        for payload in p.get("qr") or []:
            q = parse_qr(payload)
            if q:
                return q
    return None


def load_documents(paths) -> dict[str, dict]:
    docs = {}
    for p in paths:
        with open(p) as f:
            for line in f:
                d = json.loads(line)
                docs[d["id"]] = d
    return docs


def ocr_files(root: Path) -> list[Path]:
    return sorted(root.glob("*.jsonl"))
