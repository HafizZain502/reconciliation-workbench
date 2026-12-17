"""Command line entry point.

    python -m recon demo                          # the two small demonstrations, printed
    python -m recon run                           # reconcile data/sample, write data/sample/output
    python -m recon run --cutoff 2026-12-01T01:00 # move the reporting cutoff one hour later
"""
from __future__ import annotations

import argparse
from pathlib import Path

from .engine import connect, collect, reconcile, run_checks
from .parse import format_minor
from .report import write_outputs
from .scenarios import late_refund, two_totals
from .workflow import build_checks, load_sources

ROOT = Path(__file__).resolve().parent.parent


def _print_check(check: dict, only_open: bool = False) -> None:
    for s in check["currency_summary"]:
        cur = s["currency"]
        print(f"  totals: {check['left_label']} {format_minor(s['left_total'], cur)} | "
              f"{check['right_label']} {format_minor(s['right_total'], cur)} | net gap {format_minor(s['net_gap'], cur)} "
              f"= timing {format_minor(s['timing_explained'], cur)} + unexplained {format_minor(s['unexplained'], cur)} "
              f"+ not attributed {format_minor(s['not_attributed'], cur)} {cur}")
    for k in check["keys"]:
        if only_open and k["status"] == "matched":
            continue
        cur = k["currencies"]
        print(f"  {k['key']:<6} {k['status']:<17} gap {format_minor(k['gap'], cur):>7}  "
              f"unexplained {format_minor(k['unexplained'], cur):>7}")
    print(f"  result: {check['run_status']}")


def demo() -> None:
    print("1) Two reports that both total 100.00")
    _print_check(reconcile(two_totals())["checks"]["two_totals"])
    for cutoff in ("2026-12-01T00:00", "2026-12-01T01:00"):
        print(f"\n2) Late partial refund, ledger cutoff {cutoff} local (UTC+05:00)")
        _print_check(reconcile(late_refund(cutoff))["checks"]["late_refund"])


def run(args: argparse.Namespace) -> None:
    orders, processor, ledger = load_sources(args.data)
    checks = build_checks(orders, processor, ledger, period_start=args.period_start, cutoff=args.cutoff,
                          lookahead_days=args.lookahead_days, ledger_offset=args.ledger_offset)
    if args.db:
        Path(args.db).parent.mkdir(parents=True, exist_ok=True)
    conn = connect(args.db or ":memory:")
    try:
        run_id = run_checks(conn, checks)
        result = collect(conn, run_id)
    finally:
        conn.close()
    paths = write_outputs(result, args.out, "Larkfield Goods: November 2026 reconciliation (fictional data)")
    for name, check in result["checks"].items():
        matched = check["status_counts"]["matched"]
        print(f"{name}: {check['left_label']} vs {check['right_label']} ({matched} matched keys not listed)")
        _print_check(check, only_open=True)
    for p in paths:
        print(f"wrote {p}")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m recon", description="Three-source reconciliation workbench")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("demo", help="print the two demonstrations")
    r = sub.add_parser("run", help="reconcile a folder of orders, processor events and ledger entries")
    r.add_argument("--data", default=str(ROOT / "data" / "sample"))
    r.add_argument("--out", default=str(ROOT / "data" / "sample" / "output"))
    r.add_argument("--db", default="", help="optional SQLite file to keep the staged and result tables")
    r.add_argument("--period-start", default="2026-11-01T00:00")
    r.add_argument("--cutoff", default="2026-12-01T00:00", help="exclusive end of the period, local wall time")
    r.add_argument("--lookahead-days", type=int, default=7)
    r.add_argument("--ledger-offset", type=int, default=300, help="ledger reporting zone, minutes east of UTC")
    args = parser.parse_args(argv)
    if args.command == "demo":
        demo()
    else:
        run(args)


if __name__ == "__main__":
    main()
