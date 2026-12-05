"""Offline tests of the reproduction path and the on-prem decision stage (no data/, no network)."""

from __future__ import annotations

import csv
import json
import sqlite3
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SUBMISSION = ROOT / "submission.csv"


def _py(*args: str, cwd: Path = ROOT) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(ROOT / args[0]), *args[1:]], cwd=cwd, capture_output=True, text=True)


def test_the_writer_reproduces_the_committed_submission_byte_for_byte(tmp_path):
    r = _py("scripts/reproduce.py", "--writer-only", "--work", str(tmp_path))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "IDENTICAL" in r.stdout


def test_level1_rebuilds_the_submission_from_reader_csv_and_audit_trail(tmp_path):
    art = tmp_path / "artefacts"
    art.mkdir()
    with open(SUBMISSION, newline="", encoding="utf-8") as f:
        sub = list(csv.DictReader(f))
    with open(art / "rd_test.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "extraction", "vat_rows", "raw", "notes"])
        for r in sub:
            w.writerow([r["id"], r["extraction"], "[]", "", ""])
    (art / "audit_trail.jsonl").write_text(
        "".join(json.dumps({"id": r["id"], "final": r["disposition"]}) + "\n" for r in sub), encoding="utf-8")
    r = _py("scripts/reproduce.py", "--artefacts", str(art), "--work", str(tmp_path / "work"))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "level 1: IDENTICAL" in r.stdout


def test_reproduce_says_so_when_the_artefacts_are_not_committed(tmp_path):
    r = _py("scripts/reproduce.py", "--artefacts", str(tmp_path / "none"), "--work", str(tmp_path / "work"))
    assert r.returncode == 2
    assert "make freeze" in r.stdout


def _records(path: Path) -> None:
    db = sqlite3.connect(path)
    db.executescript("""
        CREATE TABLE vendors (vendor_key INTEGER, uid TEXT, name TEXT, iban TEXT);
        CREATE TABLE blacklist (uid TEXT, name TEXT, iban TEXT);
        CREATE TABLE paid_invoices (vendor_key INTEGER, invoice_number TEXT, issued_on TEXT, total REAL,
                                    currency TEXT, paid_on TEXT);
        INSERT INTO vendors VALUES (1, 'CHE-476.628.204', 'Muster AG', 'CH9300762011623852957');
    """)
    db.commit()
    db.close()


def test_rulebook_fallback_is_labelled_and_never_pays_a_failed_control(tmp_path):
    sys.path[:0] = [str(ROOT / "src")]
    from elsinore.casefile import build_case_file
    from elsinore.tools import CompanyRecords

    _records(tmp_path / "db.sqlite")
    db = CompanyRecords(str(tmp_path / "db.sqlite"))
    good = {"number": "1", "total": 108.1, "subtotal": 100.0, "issuer": {"uid": "CHE-476.628.204", "name": "Muster AG"},
            "payment": {"iban": "CH9300762011623852957"}}
    bad = {**good, "payment": {"iban": "CH9300762011623852958"}}  # check digit fails
    infer = tmp_path / "infer.jsonl"
    infer.write_text("".join(json.dumps({"id": i, "split": "test", "case": build_case_file(ex, db),
                                         "prompt": [{"role": "system", "content": ""},
                                                    {"role": "user", "content": "E1 | x"}]}, default=str) + "\n"
                             for i, ex in (("good", good), ("bad", bad))), encoding="utf-8")
    preds, trail = tmp_path / "preds.jsonl", tmp_path / "trail.jsonl"
    r = _py("scripts/local_auditor.py", "--backend", "rulebook", "--infer", str(infer), "--out", str(preds))
    assert r.returncode == 0, r.stderr
    r = _py("scripts/apply_auditor.py", "--preds", str(preds), "--infer", str(infer), "--val", str(tmp_path / "none"),
            "--trail-out", str(trail), cwd=tmp_path)
    assert r.returncode == 0, r.stderr
    t = {x["id"]: x for x in map(json.loads, open(trail, encoding="utf-8"))}
    assert t["good"]["final"] == "pay" and t["bad"]["final"] == "not_pay"
    assert {x["source"] for x in t.values()} == {"rulebook"}


def test_auditor_output_parsing_matches_the_gpu_job():
    sys.path[:0] = [str(ROOT / "scripts")]
    from local_auditor import parse

    assert parse('<|inner_prefix|>thinking {"z1_decision": "pay"}<|inner_suffix|>{"z1_decision": "not_pay"}') == {
        "z1_decision": "not_pay"}
    assert parse("no json") is None
    assert parse('{"z1_decision": "maybe"}') is None
