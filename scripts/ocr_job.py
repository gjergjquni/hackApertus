# /// script
# requires-python = ">=3.10,<3.13"
# dependencies = [
#   "paddlepaddle==3.3.1",
#   "paddleocr==3.8.0",
#   "pypdfium2>=4.30",
#   "opencv-python-headless>=4.9",
#   "huggingface_hub>=0.34",
# ]
# ///
"""OCR every page of the invoice PDFs with PP-OCRv5 (open weights), locally (on-prem) or on HF Jobs CPU shards.

On-prem (production path, `make ocr-local`): nothing is uploaded, the output is a local JSON-lines file.
  uv run scripts/ocr_job.py --pdf-root data --splits test --out out/ocr/local/test.jsonl
  Air-gapped: set PPOCR_MODEL_DIR to a folder holding PP-OCRv5_mobile_det/ and latin_PP-OCRv5_mobile_rec/
  (otherwise the open weights are downloaded once from the Hub; no invoice data is sent).

Why: Apertus vision through the gateway is resized to a fixed image budget and misreads digits on
the scans and phone photos (40 dev invoices: extraction 0.34); PP-OCRv5 reads them almost exactly.
Apertus still gives every answer: it reads this text. Born-digital pages use the PDF text layer.

Dev-time only (the PDFs must already be in the HF dataset, i.e. they LEAVE the premises):
  hf jobs run --flavor cpu-upgrade --timeout 60m -s HF_TOKEN -v hf://datasets/ORG/elsinore-sft:/repo \
    ghcr.io/astral-sh/uv:python3.12-bookworm uv run /repo/scripts/ocr_job.py \
    --pdf-root /repo/pdf --shard 0 --shards 6 --hub ORG/elsinore-sft

Per document: {"id", "split", "pages": [{"page", "width", "height", "source": "text_layer"|"ocr",
"text_layer", "lines": [[text, score, [x0, y0, x1, y1], [[x, y] x4 polygon]], ...], "qr": [payload, ...]}]}.
"""

import argparse
import json
import os
import time
from multiprocessing import Pool
from pathlib import Path

DPI = 300
DET, REC = "PP-OCRv5_mobile_det", "latin_PP-OCRv5_mobile_rec"
_ocr = None


def models():
    local = os.environ.get("PPOCR_MODEL_DIR")
    if local:  # air-gapped: weights copied in beforehand
        return {m: str(Path(local) / m) for m in (DET, REC)}
    from huggingface_hub import snapshot_download
    return {m: snapshot_download(f"PaddlePaddle/{m}") for m in (DET, REC)}


def init(paths):
    global _ocr
    os.environ.setdefault("OMP_NUM_THREADS", "2")
    from paddleocr import PaddleOCR
    _ocr = PaddleOCR(text_detection_model_name=DET, text_detection_model_dir=paths[DET],
                     text_recognition_model_name=REC, text_recognition_model_dir=paths[REC],
                     use_doc_orientation_classify=False, use_doc_unwarping=False,
                     use_textline_orientation=False, enable_mkldnn=False,
                     text_det_limit_side_len=2200, text_det_limit_type="max")


def qr_codes(img):
    import cv2
    import numpy as np
    out = []
    det = cv2.QRCodeDetector()
    arr = np.array(img.convert("L"))
    for scale in (1.0, 0.5):
        a = arr if scale == 1.0 else cv2.resize(arr, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        try:
            ok, texts, _, _ = det.detectAndDecodeMulti(a)
        except cv2.error:
            ok, texts = False, []
        if ok:
            out += [t for t in texts if t]
        if out:
            break
    return out


def do_doc(args):
    pdf_path, split = args
    import numpy as np
    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument(pdf_path)
    pages = []
    for i in range(len(doc)):
        page = doc[i]
        text_layer = page.get_textpage().get_text_range()
        img = page.render(scale=DPI / 72).to_pil().convert("RGB")
        rec = {"page": i + 1, "width": img.size[0], "height": img.size[1], "text_layer": text_layer,
               "qr": qr_codes(img), "lines": []}
        if len(text_layer.strip()) > 200:
            rec["source"] = "text_layer"
        else:
            rec["source"] = "ocr"
            res = _ocr.predict(np.array(img)[:, :, ::-1])
            for r in res:
                for t, s, b, q in zip(r["rec_texts"], r["rec_scores"], r["rec_boxes"], r["rec_polys"]):
                    rec["lines"].append([t, round(float(s), 3), [int(v) for v in b],
                                         [[int(x), int(y)] for x, y in q]])
        pages.append(rec)
        page.close()
    doc.close()
    return {"id": Path(pdf_path).stem, "split": split, "pages": pages}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf-root", required=True)
    ap.add_argument("--shard", type=int, default=0)
    ap.add_argument("--shards", type=int, default=1)
    ap.add_argument("--procs", type=int, default=3)
    ap.add_argument("--hub", default=None, help="HF dataset to upload the shard to (dev-time HF Jobs only)")
    ap.add_argument("--hub-dir", default="ocr/ppocrv5", help="folder of the shards in that dataset (v8 used ocr/ppocrv5)")
    ap.add_argument("--out", default=None, help="local output file (on-prem); default /tmp/ocr_shardKK.jsonl")
    ap.add_argument("--splits", nargs="*", default=None, help="only these sub-folders of --pdf-root, e.g. test")
    ap.add_argument("--ids", default=None, help="file with one invoice id per line: only these")
    ap.add_argument("--limit", type=int, default=None)
    a = ap.parse_args()
    if not (a.hub or a.out):
        ap.error("give --out (on-prem) or --hub (HF Jobs)")
    t0 = time.time()
    docs = sorted((str(p), p.parent.name) for p in Path(a.pdf_root).glob("*/*.pdf"))
    docs = [d for d in docs if a.splits is None or d[1] in a.splits]
    if a.ids:
        keep = {line.strip() for line in open(a.ids, encoding="utf-8") if line.strip()}
        docs = [d for d in docs if Path(d[0]).stem in keep]
    docs = docs[a.shard::a.shards][: a.limit]
    print(json.dumps({"shard": a.shard, "docs": len(docs)}), flush=True)
    paths = models()
    out = a.out or f"/tmp/ocr_shard{a.shard:02d}.jsonl"
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    # imap (not imap_unordered): lines come out in sorted document order, so reruns give the same file
    with Pool(a.procs, initializer=init, initargs=(paths,)) as pool, open(out, "w", encoding="utf-8") as f:
        for n, rec in enumerate(pool.imap(do_doc, docs), 1):
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            if n % 10 == 0:
                print(json.dumps({"done": n, "min": round((time.time() - t0) / 60, 1)}), flush=True)
    if not a.hub:
        print(json.dumps({"DONE": len(docs), "out": out, "min": round((time.time() - t0) / 60, 1)}), flush=True)
        return
    from huggingface_hub import HfApi
    HfApi().upload_file(path_or_fileobj=out, path_in_repo=f"{a.hub_dir}/shard{a.shard:02d}-of-{a.shards:02d}.jsonl",
                        repo_id=a.hub, repo_type="dataset")
    print(json.dumps({"DONE": len(docs), "min": round((time.time() - t0) / 60, 1)}), flush=True)


if __name__ == "__main__":
    main()
