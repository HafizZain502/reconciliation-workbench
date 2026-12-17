"""The generated sample, the checked-in outputs and the playground fixture.

Expected statuses come from the planted-issue list in data/sample/generate.py, written by hand.
"""
import csv
import importlib.util
import io
import json
from pathlib import Path

from recon.__main__ import main
from recon.fixtures import render as render_fixture
from recon.engine import connect, collect, run_checks
from recon.workflow import build_checks, load_sources

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = ROOT / "data" / "sample"


def _generator():
    spec = importlib.util.spec_from_file_location("generate", SAMPLE / "generate.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _result(cutoff="2026-12-01T00:00"):
    orders, processor, ledger = load_sources(SAMPLE)
    conn = connect()
    run_id = run_checks(conn, build_checks(orders, processor, ledger, period_start="2026-11-01T00:00",
                                           cutoff=cutoff))
    return collect(conn, run_id)


def _open(check):
    return {k["key"]: k["status"] for k in check["keys"] if k["status"] != "matched"}


def test_generator_is_deterministic_and_matches_checked_in_files():
    gen = _generator()
    first, second = gen.render(), gen.render()
    assert first == second
    for name, text in first.items():
        assert (SAMPLE / name).read_text(encoding="utf-8") == text, f"{name} is stale: run the generator"


def test_sample_shape():
    orders, processor, ledger = load_sources(SAMPLE)
    assert len(orders) == 42                     # 30 ordinary + 12 planted
    assert any(r["order_id"].startswith("#") for r in orders)
    assert all(len(r["event_id"]) == 16 for r in processor)
    assert {r["currency"] for r in orders} == {"USD", "EUR"}


def test_planted_issues_in_processor_vs_ledger():
    check = _result()["checks"]["processor_vs_ledger"]
    assert _open(check) == {
        "000739": "missing_in_right",
        "739": "missing_in_left",
        "M5038": "currency_mismatch",
        "W-10031": "timing",
        "W-10032": "timing",
        "W-10033": "amount_mismatch",
        "W-10034": "missing_in_right",
        "W-10036": "ambiguous_duplicate",
        "W-10037": "unknown_amount",
    }
    keys = {k["key"]: k for k in check["keys"]}
    assert keys["W-10031"]["timing_explained"] == -2000
    assert keys["W-10032"]["timing_explained"] == 6450
    assert keys["W-10033"]["unexplained"] == -1250
    assert keys["W-10034"]["unexplained"] == 3999
    assert keys["000739"]["hint"] == "possible match if leading zeros were ignored: 739"
    assert keys["W-10035"]["status"] == "matched"  # the repeated export row does not double the capture
    reasons = sorted((a["side"], a["line_id"], a["reason"]) for a in check["excluded_lines"])
    assert ("right", "JE-90036", "duplicate_id_conflict") in reasons
    assert sum(1 for r in reasons if r[2] == "duplicate_id_conflict") == 2
    assert sum(1 for r in reasons if r[2] == "duplicate_id_exact_copy") == 1
    assert sum(1 for r in reasons if r[2] == "event_type_not_reconciled") == 1
    assert sum(1 for r in reasons if r[2] == "amount_unknown") == 1


def test_planted_issues_in_orders_vs_captures():
    check = _result()["checks"]["orders_vs_captures"]
    assert _open(check) == {"W-10040": "amount_mismatch", "W-10041": "timing"}
    keys = {k["key"]: k for k in check["keys"]}
    assert keys["W-10040"]["unexplained"] == 2000
    assert keys["W-10041"]["timing_explained"] == 1875


def test_later_cutoff_moves_timing_items_but_not_the_unexplained_money():
    midnight = _result("2026-12-01T00:00")["checks"]["processor_vs_ledger"]
    one_am = _result("2026-12-01T01:00")["checks"]["processor_vs_ledger"]
    usd = lambda c: next(s for s in c["currency_summary"] if s["currency"] == "USD")  # noqa: E731
    assert usd(midnight)["unexplained"] == usd(one_am)["unexplained"] == 4310 - 4310 - 1250 + 3999
    assert _open(one_am)["W-10041"] == "timing"       # 00:20 UTC capture is now in the processor period
    assert "W-10031" not in _open(one_am)              # the 00:40 local ledger refund is now inside


def test_checked_in_outputs_are_current_and_reruns_are_identical(tmp_path):
    db = tmp_path / "recon.sqlite"
    for out in (tmp_path / "a", tmp_path / "b"):
        main(["run", "--out", str(out), "--db", str(db)])
    for name in ("exceptions.csv", "key_results.csv", "excluded_lines.csv", "report.md"):
        a = (tmp_path / "a" / name).read_bytes()
        assert a == (tmp_path / "b" / name).read_bytes()
        assert a == (SAMPLE / "output" / name).read_bytes(), f"{name} is stale: run python -m recon run"


def test_exception_export_lists_only_open_keys():
    rows = list(csv.DictReader(io.StringIO((SAMPLE / "output" / "exceptions.csv").read_text())))
    assert len(rows) == 11  # 9 in processor_vs_ledger + 2 in orders_vs_captures
    assert {r["needs_action"] for r in rows if r["status"] == "timing"} == {"no"}
    assert all(r["status"] != "matched" for r in rows)
    zero_padded = next(r for r in rows if r["key"] == "000739")
    assert zero_padded["key"] == "000739"  # leading zeros survive the CSV writer


def test_playground_fixture_is_current():
    fixture_text, manifest_text = render_fixture()
    assert (ROOT / "data" / "playground" / "reconciliation.json").read_text(encoding="utf-8") == fixture_text
    assert (ROOT / "data" / "playground" / "manifest.json").read_text(encoding="utf-8") == manifest_text


def test_manifest_carries_the_hand_checked_answers():
    m = json.loads((ROOT / "data" / "playground" / "manifest.json").read_text())
    two = m["expected"]["two_totals"]["2026-12-01T00:00"]
    assert two["currency_summary"][0]["net_gap"] == 0
    assert two["status_counts"] == {"matched": 1, "missing_in_left": 1, "missing_in_right": 1}
    late = m["expected"]["late_refund"]
    assert late["2026-12-01T00:00"]["currency_summary"][0]["timing_explained"] == -2000
    assert late["2026-12-01T01:00"]["currency_summary"][0]["timing_explained"] == 0
    assert {v["currency_summary"][0]["unexplained"] for v in late.values()} == {-1500}
