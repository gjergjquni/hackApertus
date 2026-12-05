"""Read invoices: OCR documents -> CSV of grounded extractions (id, extraction, vat_rows, raw, notes).

  python3 scripts/reader.py --ocr out/ocr/shards/*.jsonl --split test --out out/rd_test.csv
  python3 scripts/reader.py --ocr out/ocr/shards/*.jsonl --ids out/val_ids.txt --out out/rd_val.csv

The Reader itself is elsinore.reader (see docs/SYSTEM.md). Gateway: LLM_BASE_URL, LLM_API_KEY.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]
from elsinore.reader import Reader, Reading  # noqa: E402
from elsinore.reader.text import load_documents  # noqa: E402
from elsinore.settings import SETTINGS  # noqa: E402


def select_ids(docs: dict, split: str, ids_file: str | None) -> list[str]:
    if ids_file:
        ids = [line.strip() for line in open(ids_file, encoding="utf-8") if line.strip()]
    elif split == "test":
        ids = [r["id"] for r in csv.DictReader(open(SETTINGS.data_dir / "submission.csv", encoding="utf-8"))]
    else:
        ids = sorted(i for i, d in docs.items() if d["split"] == split)
    return [i for i in ids if i in docs]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ocr", nargs="+", required=True, help="OCR job output (JSON lines)")
    ap.add_argument("--split", default="test")
    ap.add_argument("--ids", default=None, help="file with one invoice id per line")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--prompt", default="v2")
    ap.add_argument("--one-view", action="store_true", help="row view only (no layout view for the invoice number)")
    a = ap.parse_args()

    docs = load_documents(a.ocr)
    ids = select_ids(docs, a.split, a.ids)[: a.limit]
    reader = Reader.from_settings(prompt_version=a.prompt, two_views=not a.one_view)

    def read(i: str) -> Reading:
        try:
            return reader.read(docs[i])
        except Exception as e:  # noqa: BLE001 - one bad invoice must not stop the batch
            return Reading(i, None, notes=[f"ERROR {type(e).__name__}: {e}"[:300]])

    with ThreadPoolExecutor(a.workers) as pool:
        readings = list(pool.map(read, ids))
    with open(a.out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "extraction", "vat_rows", "raw", "notes"])
        for r in readings:
            w.writerow([r.id, json.dumps(r.extraction, ensure_ascii=False) if r.extraction else "",
                        json.dumps(r.vat_rows), json.dumps(r.raw, ensure_ascii=False) if r.raw else "",
                        "; ".join(r.notes)])
    print(json.dumps({"n": len(readings), "failed": sum(r.extraction is None for r in readings)}))


if __name__ == "__main__":
    main()
