"""Build the playground fixture: exact inputs plus the outputs a JavaScript port must reproduce.

    python scripts/export_playground.py   # writes data/playground/reconciliation.json and manifest.json
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import re
from pathlib import Path

from .engine import Check, Window, reconcile
from .scenarios import LATE_REFUND_CUTOFFS, late_refund, two_totals
from .workflow import build_checks, load_sources

ROOT = Path(__file__).resolve().parent.parent
SCHEMA_VERSION = 1
ENGINE_FILES = ["recon/parse.py", "recon/engine.py", "sql/00_schema.sql", "sql/01_line_audit.sql",
                "sql/02_key_result.sql", "sql/03_hints.sql", "sql/04_currency_summary.sql"]
SAMPLE_FILES = ["data/sample/orders.csv", "data/sample/processor_events.csv", "data/sample/ledger_entries.csv"]
SAMPLE_CUTOFFS = ["2026-12-01T00:00", "2026-12-01T01:00"]


def generator_version() -> str:
    spec = importlib.util.spec_from_file_location("generate", ROOT / "data" / "sample" / "generate.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.GENERATOR_VERSION


def _sha(paths: list[str]) -> str:
    h = hashlib.sha256()
    for p in paths:
        h.update(p.encode())
        h.update((ROOT / p).read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()


def _expected(check: Check) -> dict:
    result = reconcile(check)["checks"][check.name]
    bounds = {side: dict(zip(("start_utc", "cutoff_utc", "lookahead_end_utc"), check.window.bounds(side)))
              for side in ("left", "right")}
    return {
        "window_utc": bounds,
        "run_status": result["run_status"],
        "status_counts": {k: v for k, v in result["status_counts"].items() if v},
        "currency_summary": result["currency_summary"],
        "keys": result["keys"],
        "lines": [{k: a[k] for k in ("side", "seq", "source_row", "line_id", "key", "currency", "amount_minor", "ts_utc",
                                     "dup_class", "window_class", "usable", "reason")} for a in result["audit"]],
    }


def _scenario(sid: str, title: str, question: str, make, cutoffs: list[str]) -> dict:
    base = make(cutoffs[0])
    w = base.window.as_dict()
    w.pop("cutoff")
    return {
        "id": sid,
        "title": title,
        "question": question,
        "left_label": base.left_label,
        "right_label": base.right_label,
        "inputs": {"left": base.left, "right": base.right},
        "window": w,
        "variants": [{"cutoff": c, "expected": _expected(make(c))} for c in cutoffs],
    }


def _sample_check(cutoff: str) -> Check:
    orders, processor, ledger = load_sources(ROOT / "data" / "sample")
    checks = build_checks(orders, processor, ledger, period_start="2026-11-01T00:00", cutoff=cutoff)
    check = next(c for c in checks if c.name == "processor_vs_ledger")
    return Check("sample_processor_vs_ledger", check.left_label, check.right_label, check.left, check.right,
                 check.window)


def build_fixture() -> dict:
    return {
        "schema_version": SCHEMA_VERSION,
        "generator_version": generator_version(),
        "rules": "docs/rules.md",
        "amounts": "integer minor units (cents for USD and EUR); inputs are decimal strings",
        "timestamps": "inputs are ISO 8601 with an offset; outputs are UTC 'YYYY-MM-DDTHH:MM:SSZ'",
        "scenarios": [
            _scenario("two_totals", "Two reports, same total",
                      "Both reports total 100.00. Would you sign off?", lambda c: two_totals(), ["2026-12-01T00:00"]),
            _scenario("late_refund", "A refund after midnight somewhere else",
                      "The processor and the ledger differ by 35.00. How much of it is real?",
                      late_refund, LATE_REFUND_CUTOFFS),
            _scenario("sample_processor_vs_ledger", "Larkfield Goods, November 2026 (fictional)",
                      "Processor net versus ledger for one month of a fictional merchant.",
                      _sample_check, SAMPLE_CUTOFFS),
        ],
    }


def build_manifest(fixture: dict, fixture_text: str) -> dict:
    expected = {}
    for s in fixture["scenarios"]:
        expected[s["id"]] = {
            v["cutoff"]: {
                "run_status": v["expected"]["run_status"],
                "status_counts": v["expected"]["status_counts"],
                "currency_summary": v["expected"]["currency_summary"],
            }
            for v in s["variants"]
        }
    return {
        "fixture": "reconciliation.json",
        "fixture_sha256": hashlib.sha256(fixture_text.encode()).hexdigest(),
        "schema_version": SCHEMA_VERSION,
        "generator_version": fixture["generator_version"],
        "source_repository": "reconciliation-workbench",
        "engine_sha256": _sha(ENGINE_FILES),
        "sample_sha256": _sha(SAMPLE_FILES),
        "refresh_command": "python scripts/export_playground.py",
        "expected": expected,
    }


def _compact_json(obj) -> str:
    """Indented JSON, but each flat object (one row) on a single line: readable and diff-friendly."""
    text = json.dumps(obj, indent=1)
    return re.sub(r"\{\n\s+([^{}\[\]]*?)\n\s*\}",
                  lambda m: "{" + re.sub(r",\n\s+", ", ", m.group(1)) + "}", text)


def render() -> tuple[str, str]:
    fixture = build_fixture()
    fixture_text = _compact_json(fixture) + "\n"
    manifest_text = json.dumps(build_manifest(fixture, fixture_text), indent=2) + "\n"
    return fixture_text, manifest_text


def write(target: Path = ROOT / "data" / "playground") -> list[Path]:
    target.mkdir(parents=True, exist_ok=True)
    fixture_text, manifest_text = render()
    paths = [target / "reconciliation.json", target / "manifest.json"]
    paths[0].write_text(fixture_text, encoding="utf-8")
    paths[1].write_text(manifest_text, encoding="utf-8")
    return paths
