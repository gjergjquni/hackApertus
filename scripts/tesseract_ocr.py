"""Second, independent OCR (Tesseract 5, deu+fra+ita+eng, 300 dpi) of the pages PP-OCRv5 read, as a witness
for misreads both language-model readers would copy from one OCR. Output: out/tess/<id>.jsonl-style
document lines with the same page shape as the OCR job (source "ocr", text in "tess_text").

  python3 scripts/tesseract_ocr.py --ocr out/ocr/shards/*.jsonl --pdfs data/test data/train --out out/tess
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from elsinore.reader.text import load_documents  # noqa: E402


def ocr_doc(args) -> tuple[str, list]:
    doc_id, pdf, pages = args
    out = []
    with tempfile.TemporaryDirectory() as tmp:
        for k, src in enumerate(pages, start=1):
            if src == "text_layer":
                out.append(None)
                continue
            png = Path(tmp) / f"p{k}"
            subprocess.run(["pdftoppm", "-r", "300", "-f", str(k), "-l", str(k), "-png", "-singlefile", pdf, str(png)],
                           check=True, capture_output=True)
            r = subprocess.run(["tesseract", f"{png}.png", "-", "-l", "deu+fra+ita+eng", "--psm", "3"],
                               capture_output=True, text=True, env={"OMP_THREAD_LIMIT": "1", "PATH": "/usr/bin:/usr/local/bin"})
            out.append(r.stdout)
    return doc_id, out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ocr", nargs="+", required=True)
    ap.add_argument("--pdfs", nargs="+", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    docs = load_documents(a.ocr)
    pdfs = {p.stem: p for d in a.pdfs for p in Path(d).glob("*.pdf")}
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    todo = [(i, str(pdfs[i]), [p["source"] for p in d["pages"]]) for i, d in docs.items()
            if i in pdfs and not (out / f"{i}.json").exists() and any(p["source"] != "text_layer" for p in d["pages"])]
    with ProcessPoolExecutor(a.workers) as ex:
        for doc_id, pages in ex.map(ocr_doc, todo):
            (out / f"{doc_id}.json").write_text(json.dumps(pages, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
