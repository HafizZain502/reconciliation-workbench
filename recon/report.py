"""CSV exports and a plain-language Markdown report. Output is byte-for-byte deterministic."""
from __future__ import annotations

import csv
import io
from pathlib import Path

from .engine import EXCEPTION_STATUSES, OUT_OF_SCOPE_REASONS, STATUS_ORDER
from .parse import format_minor

STATUS_TEXT = {
    "matched": "in-period amounts agree",
    "timing": "known timing item: the difference is cleared by a line just after the cutoff",
    "missing_in_left": "present on the right side only",
    "missing_in_right": "present on the left side only",
    "amount_mismatch": "amounts differ and late lines do not explain all of it",
    "currency_mismatch": "the sides use different currencies, so amounts are not compared",
    "unknown_amount": "at least one amount is blank or unusable, so the key cannot be called matched",
    "ambiguous_duplicate": "a row ID appears twice with different contents; neither copy is used",
}

KEY_COLUMNS = ["check", "key", "currency", "status", "needs_action", "left_in_period", "right_in_period", "gap",
               "left_late", "right_late", "timing_explained", "unexplained", "left_lines", "right_lines", "hint"]
AUDIT_COLUMNS = ["check", "side", "source_label", "row", "line_id", "key", "currency", "amount", "ts_utc",
                 "window", "reason"]


def _fmt(value, currency: str) -> str:
    if value is None:
        return ""
    if "," in currency:  # mixed currencies: amounts are not shown as one number
        return ""
    return format_minor(value, currency)


def key_rows(result: dict, only_open: bool = False) -> list[dict]:
    rows = []
    for name, check in result["checks"].items():
        for k in check["keys"]:
            if only_open and k["status"] == "matched":
                continue
            cur = k["currencies"]
            rows.append({
                "check": name,
                "key": k["key"],
                "currency": cur,
                "status": k["status"],
                "needs_action": "yes" if k["status"] in EXCEPTION_STATUSES else "no",
                "left_in_period": _fmt(k["left_in_period"], cur),
                "right_in_period": _fmt(k["right_in_period"], cur),
                "gap": _fmt(k["gap"], cur),
                "left_late": _fmt(k["left_late"], cur),
                "right_late": _fmt(k["right_late"], cur),
                "timing_explained": _fmt(k["timing_explained"], cur),
                "unexplained": _fmt(k["unexplained"], cur),
                "left_lines": k["left_lines"],
                "right_lines": k["right_lines"],
                "hint": k["hint"] or "",
            })
    return rows


def audit_rows(result: dict) -> list[dict]:
    rows = []
    for name, check in result["checks"].items():
        for a in check["excluded_lines"]:
            rows.append({
                "check": name,
                "side": a["side"],
                "source_label": check["left_label"] if a["side"] == "left" else check["right_label"],
                "row": a["source_row"] if a["source_row"] is not None else a["seq"],
                "line_id": a["line_id"],
                "key": a["key"],
                "currency": a["currency"],
                "amount": _fmt(a["amount_minor"], a["currency"]),
                "ts_utc": a["ts_utc"] or "",
                "window": a["window_class"],
                "reason": a["reason"],
            })
    return rows


def to_csv(rows: list[dict], columns: list[str]) -> str:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=columns, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue()


def _money_line(label: str, value: int, currency: str) -> str:
    return f"| {label} | {format_minor(value, currency)} {currency} |"


def markdown_report(result: dict, title: str) -> str:
    out = [f"# {title}", "", f"Run ID `{result['run_id']}` (a hash of the inputs and parameters; "
           "an identical rerun produces the same ID and the same files).", ""]
    for name, check in result["checks"].items():
        w = check["window"]
        out += [f"## {name}: {check['left_label']} vs {check['right_label']}", ""]
        out += [f"**Result: {check['run_status']}.** Period {w['period_start']} to {w['cutoff']} local time "
                f"(left UTC{w['left_offset_minutes'] / 60:+.0f}, right UTC{w['right_offset_minutes'] / 60:+.0f}); "
                f"lines up to {w['lookahead_days']} days after the cutoff can explain timing differences.", ""]
        for s in check["currency_summary"]:
            cur = s["currency"]
            out += [f"### Totals in {cur}", "", "| Measure | Amount |", "|---|---:|",
                    _money_line(f"{check['left_label']} total", s["left_total"], cur),
                    _money_line(f"{check['right_label']} total", s["right_total"], cur),
                    _money_line("Net gap (left minus right)", s["net_gap"], cur),
                    _money_line("Explained by timing items", s["timing_explained"], cur),
                    _money_line("Unexplained", s["unexplained"], cur),
                    _money_line("Not attributed (keys with unknown amounts, duplicates or currency issues)",
                                s["not_attributed"], cur), ""]
        counts = check["status_counts"]
        total_keys = sum(counts.values())
        out += [f"### Keys by status ({total_keys} keys)", "", "| Status | Keys | Meaning |", "|---|---:|---|"]
        for status in STATUS_ORDER:
            if counts[status]:
                out.append(f"| {status} | {counts[status]} | {STATUS_TEXT[status]} |")
        out.append("")
        open_keys = [k for k in check["keys"] if k["status"] != "matched"]
        if open_keys:
            out += ["### Keys that are not matched", "", "| Key | Status | Gap | Timing | Unexplained | Note |",
                    "|---|---|---:|---:|---:|---|"]
            for k in open_keys:
                cur = k["currencies"]
                out.append(f"| `{k['key']}` | {k['status']} | {_fmt(k['gap'], cur)} | "
                           f"{_fmt(k['timing_explained'], cur)} | {_fmt(k['unexplained'], cur)} | "
                           f"{k['hint'] or cur} |")
            out.append("")
        excluded = check["excluded_lines"]
        if excluded:
            out += ["### Lines left out of the totals", "", "| Side | CSV line | Line ID | Key | Reason |",
                    "|---|---:|---|---|---|"]
            for a in excluded:
                label = check["left_label"] if a["side"] == "left" else check["right_label"]
                note = " (out of scope)" if a["reason"] in OUT_OF_SCOPE_REASONS else ""
                row = a["source_row"] if a["source_row"] is not None else a["seq"]
                out.append(f"| {label} | {row} | `{a['line_id']}` | `{a['key']}` | {a['reason']}{note} |")
            out.append("")
    out += ["## How to read this", "",
            "- A zero net gap is not a clean result. Only `clean` means every key matched and no line was set aside.",
            "- `timing` items are cleared by a line dated after the cutoff. Check that line exists next period.",
            "- `unexplained` money has no late line to account for it. That is the number to investigate.",
            "- Rules and their order are in docs/rules.md.", ""]
    return "\n".join(out)


def write_outputs(result: dict, out_dir: str | Path, title: str) -> list[Path]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = {
        "exceptions.csv": to_csv(key_rows(result, only_open=True), KEY_COLUMNS),
        "key_results.csv": to_csv(key_rows(result), KEY_COLUMNS),
        "excluded_lines.csv": to_csv(audit_rows(result), AUDIT_COLUMNS),
        "report.md": markdown_report(result, title),
    }
    paths = []
    for name, text in files.items():
        path = out_dir / name
        path.write_text(text, encoding="utf-8")
        paths.append(path)
    return paths
