"""Rebuild the committed submission.csv from committed intermediate artefacts and check it is byte-identical.

  python3 scripts/reproduce.py                # make reproduce: every level the artefacts allow
  python3 scripts/reproduce.py --writer-only  # make reproduce-writer: submission.csv -> writer -> same bytes
  python3 scripts/reproduce.py --freeze       # make freeze: copy the run's intermediates into artefacts/test

Levels (each runs when its inputs are committed; nothing here calls a network service):
  1. artefacts/test/rd_test.csv + audit_trail.jsonl --make_submission.py--> submission.csv, compared byte for byte
  2. artefacts/test/ocr_test.jsonl + reader_cache/ --Reader, cache only--> rd_test.csv, extractions compared
     (needs data/elsinore.sqlite; LLM_BASE_URL is removed, so a cache miss is an error, never a new call)
  3. artefacts/test/rd_test.csv + preds_test.jsonl --case files + guardrail--> audit trail, decisions compared
     (needs data/elsinore.sqlite)
Exit code: 0 all levels run were identical, 1 a difference, 2 level 1 impossible (artefacts not committed).
"""

from __future__ import annotations

import argparse
import csv
import filecmp
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]
csv.field_size_limit(10**9)
WORK = ROOT / "out" / "reproduce"
DB = ROOT / "data" / "elsinore.sqlite"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def run(*cmd: str, env: dict | None = None) -> None:
    print("  $", " ".join(cmd), flush=True)
    subprocess.run([sys.executable, *cmd], cwd=ROOT, check=True, env=env)


def rows(p: Path) -> dict[str, dict]:
    with open(p, newline="", encoding="utf-8") as f:
        return {r["id"]: r for r in csv.DictReader(f)}


def ids_file(target: Path) -> Path:
    """The test ids, in order: Kaggle's sample submission if downloaded, else the committed submission."""
    sample = ROOT / "data" / "submission.csv"
    return sample if sample.exists() else target


def writer_only(target: Path) -> int:
    from invoice.submission import write_submission
    table = rows(target)
    out = WORK / "submission_writer.csv"
    write_submission([(i, json.loads(r["extraction"]), r["disposition"]) for i, r in table.items()], out)
    same = filecmp.cmp(out, target, shallow=False)
    print(f"writer round trip: {'IDENTICAL' if same else 'DIFFERENT'} ({sha(out)[:16]} vs {sha(target)[:16]})")
    return 0 if same else 1


def level1(art: Path, target: Path) -> int:
    out = WORK / "submission.csv"
    ids = ids_file(target)
    run("scripts/make_submission.py", "--reader", str(art / "rd_test.csv"), "--trail", str(art / "audit_trail.jsonl"),
        "--ids", str(ids), "--out", str(out))
    if filecmp.cmp(out, target, shallow=False):
        print(f"level 1: IDENTICAL  sha256 {sha(out)}")
        return 0
    a, b = rows(out), rows(target)
    diff = [i for i in b if a.get(i) != b[i]]
    print(f"level 1: DIFFERENT  {len(diff)} rows differ, e.g. {diff[:5]}")
    return 1


def level2(art: Path, target: Path) -> int:
    env = {k: v for k, v in os.environ.items() if k not in ("LLM_BASE_URL", "LLM_API_KEY")}
    env["ELSINORE_LLM_CACHE"] = str(art / "reader_cache")
    ids = WORK / "ids.txt"
    ids.write_text("\n".join(rows(target)) + "\n", encoding="utf-8")
    out = WORK / "rd_test.csv"
    run("scripts/reader.py", "--ocr", str(art / "ocr_test.jsonl"), "--ids", str(ids), "--out", str(out), env=env)
    a, b = rows(out), rows(art / "rd_test.csv")
    diff = [i for i in b if (a.get(i) or {}).get("extraction") != b[i]["extraction"]]
    print(f"level 2 (Reader replay from cache): {'IDENTICAL' if not diff else f'{len(diff)} extractions differ, e.g. {diff[:5]}'}")
    return 1 if diff else 0


def level3(art: Path) -> int:
    infer = WORK / "infer_test.jsonl"
    trail = WORK / "audit_trail.jsonl"
    run("scripts/make_prompts.py", "--reader", str(art / "rd_test.csv"), "--split", "test",
        "--out", str(infer))
    run("scripts/apply_auditor.py", "--preds", str(art / "preds_test.jsonl"), "--infer", str(infer),
        "--val", str(WORK / "no_val.jsonl"), "--trail-out", str(trail))
    final = lambda p: {t["id"]: t["final"] for t in map(json.loads, open(p, encoding="utf-8"))}  # noqa: E731
    a, b = final(trail), final(art / "audit_trail.jsonl")
    diff = [i for i in b if a.get(i) != b[i]]
    print(f"level 3 (guardrail replay): {'IDENTICAL' if not diff else f'{len(diff)} decisions differ, e.g. {diff[:5]}'}")
    return 1 if diff else 0


def freeze(art: Path, ocr_glob: str, target: Path) -> int:
    """Copy the intermediates of the run that produced submission.csv into the repository (then commit them)."""
    from elsinore.reader.text import load_documents
    art.mkdir(parents=True, exist_ok=True)
    must = {"rd_test.csv": ROOT / "out/rd_test.csv", "audit_trail.jsonl": ROOT / "out/audit_trail.jsonl"}
    optional = {"preds_test.jsonl": ROOT / "out/preds_rd/preds_test.jsonl"}
    for name, src in {**must, **optional}.items():
        if src.exists():
            shutil.copyfile(src, art / name)
        elif name in must:
            sys.exit(f"{src} not found: run the pipeline first (make predict)")
    ocr = sorted(ROOT.glob(ocr_glob))
    if ocr:
        test = rows(target)
        docs = load_documents(ocr)
        (art / "ocr_test.jsonl").write_text("".join(json.dumps(docs[i], ensure_ascii=False) + "\n"
                                                    for i in test if i in docs), encoding="utf-8")
    cache = ROOT / "cache" / "reader"
    if cache.exists():
        shutil.copytree(cache, art / "reader_cache", dirs_exist_ok=True)
    sums = [f"{sha(p)}  {p.relative_to(art)}" for p in sorted(art.rglob("*")) if p.is_file() and p.name != "SHA256SUMS"]
    (art / "SHA256SUMS").write_text("\n".join(sums) + "\n", encoding="utf-8")
    print(f"froze {len(sums)} files into {art}; now run `make reproduce` and commit them")
    return 0


def main() -> int:
    global WORK
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--artefacts", type=Path, default=ROOT / "artefacts" / "test")
    ap.add_argument("--target", type=Path, default=ROOT / "submission.csv")
    ap.add_argument("--writer-only", action="store_true")
    ap.add_argument("--freeze", action="store_true")
    ap.add_argument("--work", type=Path, default=WORK, help="scratch folder for the rebuilt files")
    ap.add_argument("--ocr", default="out/ocr/*/*.jsonl", help="(--freeze) OCR files, glob relative to the repo")
    a = ap.parse_args()
    art, target, WORK = a.artefacts.resolve(), a.target.resolve(), a.work.resolve()
    WORK.mkdir(parents=True, exist_ok=True)
    if a.freeze:
        return freeze(art, a.ocr, target)
    if a.writer_only:
        return writer_only(target)
    if not ((art / "rd_test.csv").exists() and (art / "audit_trail.jsonl").exists()):
        print(f"cannot reproduce: {art}/rd_test.csv and audit_trail.jsonl are not committed.\n"
              "The team runs `make freeze` on the machine that produced submission.csv, then commits artefacts/.\n"
              "Meanwhile `make reproduce-writer` checks only the last stage (the CSV writer).")
        return 2
    status = level1(art, target)
    for name, ready, check in (
        ("level 2", (art / "ocr_test.jsonl").exists() and (art / "reader_cache").exists(), lambda: level2(art, target)),
        ("level 3", (art / "preds_test.jsonl").exists(), lambda: level3(art)),
    ):
        if not ready:
            print(f"{name} skipped: its artefacts are not committed")
        elif not DB.exists():
            print(f"{name} skipped: data/elsinore.sqlite missing (make download-data)")
        else:
            status |= check()
    return status


if __name__ == "__main__":
    sys.exit(main())
