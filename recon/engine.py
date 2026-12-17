"""Two-sided reconciliation engine: Python stages parsed lines, SQLite does the matching.

A *check* compares a left source with a right source. Each input line is a dict of
strings: line_id, key, currency, amount, ts and an optional issue (a reason the
line must not be used, set by the caller, for example an unsupported event type).
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from .parse import local_to_utc, normalize_key, parse_amount, parse_timestamp

SQL_DIR = Path(__file__).resolve().parent.parent / "sql"
SQL_STEPS = ["01_line_audit.sql", "02_key_result.sql", "03_hints.sql", "04_currency_summary.sql"]
RESULT_TABLES = ["run", "staged_line", "side_window", "line_audit", "key_result", "currency_summary"]

STATUS_ORDER = [
    "matched",
    "timing",
    "missing_in_left",
    "missing_in_right",
    "amount_mismatch",
    "currency_mismatch",
    "unknown_amount",
    "ambiguous_duplicate",
]
EXCEPTION_STATUSES = set(STATUS_ORDER) - {"matched", "timing"}
# Recorded in the audit, but not problems in themselves: lines outside the window and
# processor events that do not move money (for example authorizations).
OUT_OF_SCOPE_REASONS = {"before_period", "after_lookahead", "event_type_not_reconciled"}


@dataclass
class Window:
    """Reporting window in local wall time. Each side converts it with its own UTC offset."""

    period_start: str              # 'YYYY-MM-DDTHH:MM', inclusive
    cutoff: str                    # 'YYYY-MM-DDTHH:MM', exclusive end of the period
    lookahead_days: int = 7        # how far past the cutoff a line still counts as a timing item
    left_offset_minutes: int = 0
    right_offset_minutes: int = 0

    def bounds(self, side: str) -> tuple[str, str, str]:
        offset = self.left_offset_minutes if side == "left" else self.right_offset_minutes
        lookahead_end = (datetime.fromisoformat(self.cutoff) + timedelta(days=self.lookahead_days)).strftime(
            "%Y-%m-%dT%H:%M"
        )
        return (
            local_to_utc(self.period_start, offset),
            local_to_utc(self.cutoff, offset),
            local_to_utc(lookahead_end, offset),
        )

    def as_dict(self) -> dict:
        return {
            "period_start": self.period_start,
            "cutoff": self.cutoff,
            "lookahead_days": self.lookahead_days,
            "left_offset_minutes": self.left_offset_minutes,
            "right_offset_minutes": self.right_offset_minutes,
        }


@dataclass
class Check:
    name: str
    left_label: str
    right_label: str
    left: list[dict]
    right: list[dict]
    window: Window
    meta: dict = field(default_factory=dict)


def stage_line(raw: dict) -> dict:
    """Apply the parsing rules to one raw line. Pure function, easy to port."""
    line_id = (raw.get("line_id") or "").strip()
    raw_key = raw.get("key") or ""
    key = normalize_key(raw_key)
    currency = (raw.get("currency") or "").strip().upper()
    amount_raw = raw.get("amount") if raw.get("amount") is not None else ""
    ts_raw = raw.get("ts") or ""
    ts_utc, ts_issue = parse_timestamp(ts_raw)
    amount_minor, amount_issue = parse_amount(amount_raw, currency)
    fatal = raw.get("issue") or None
    if fatal is None and not line_id:
        fatal = "line_id_missing"
    if fatal is None and not key:
        fatal = "key_missing"
    if fatal is None and ts_issue:
        fatal = ts_issue
    amount_part = str(amount_minor) if amount_minor is not None else f"?{amount_issue}:{amount_raw.strip()}"
    return {
        "source_row": raw.get("source_row"),
        "line_id": line_id,
        "raw_key": raw_key,
        "key": key,
        "currency": currency,
        "amount_raw": amount_raw,
        "amount_minor": amount_minor,
        "ts_raw": ts_raw,
        "ts_utc": ts_utc,
        "fatal_issue": fatal,
        "amount_issue": amount_issue,
        "signature": f"{key}|{currency}|{amount_part}|{ts_utc}",
    }


def run_id_for(checks: list[Check]) -> str:
    """Stable ID from inputs and parameters only, so an identical rerun reuses the same ID."""
    payload = [
        {"name": c.name, "left": c.left, "right": c.right, "window": c.window.as_dict()} for c in checks
    ]
    blob = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(blob).hexdigest()[:12]


def connect(path: str | Path = ":memory:") -> sqlite3.Connection:
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.executescript((SQL_DIR / "00_schema.sql").read_text())
    return conn


def run_checks(conn: sqlite3.Connection, checks: list[Check]) -> str:
    """Stage, transform and store results for a set of checks. Returns the run_id.

    Rows from an earlier run with the same run_id are deleted first, so reruns are idempotent.
    """
    run_id = run_id_for(checks)
    with conn:
        for table in RESULT_TABLES:
            conn.execute(f"DELETE FROM {table} WHERE run_id = ?", (run_id,))
        for check in checks:
            conn.execute(
                "INSERT INTO run VALUES (?, ?, ?, ?, ?)",
                (run_id, check.name, check.left_label, check.right_label,
                 json.dumps(check.window.as_dict(), sort_keys=True)),
            )
            for side, lines in (("left", check.left), ("right", check.right)):
                start, cutoff, end = check.window.bounds(side)
                conn.execute(
                    "INSERT INTO side_window VALUES (?, ?, ?, ?, ?, ?)",
                    (run_id, check.name, side, start, cutoff, end),
                )
                for seq, raw in enumerate(lines, start=1):
                    s = stage_line(raw)
                    conn.execute(
                        "INSERT INTO staged_line VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (run_id, check.name, side, seq, s["source_row"], s["line_id"], s["raw_key"], s["key"],
                         s["currency"], s["amount_raw"], s["amount_minor"], s["ts_raw"], s["ts_utc"],
                         s["fatal_issue"], s["amount_issue"], s["signature"]),
                    )
        for step in SQL_STEPS:
            conn.execute((SQL_DIR / step).read_text(), {"run_id": run_id})
    return run_id


def collect(conn: sqlite3.Connection, run_id: str) -> dict:
    """Read a run back as plain data (dicts, ints, strings) in a deterministic order."""
    out = {"run_id": run_id, "checks": {}}
    runs = conn.execute("SELECT * FROM run WHERE run_id = ? ORDER BY check_name", (run_id,)).fetchall()
    for r in runs:
        name = r["check_name"]
        keys = [dict(row) for row in conn.execute(
            "SELECT * FROM key_result WHERE run_id = ? AND check_name = ? ORDER BY key", (run_id, name))]
        for k in keys:
            k.pop("run_id")
            k.pop("check_name")
        audit = [dict(row) for row in conn.execute(
            "SELECT side, seq, source_row, line_id, key, currency, amount_minor, ts_utc, dup_class, window_class, usable, reason "
            "FROM line_audit WHERE run_id = ? AND check_name = ? ORDER BY side, seq", (run_id, name))]
        summary = [dict(row) for row in conn.execute(
            "SELECT currency, left_total, right_total, net_gap, timing_explained, unexplained, not_attributed "
            "FROM currency_summary WHERE run_id = ? AND check_name = ? ORDER BY currency", (run_id, name))]
        counts = {status: 0 for status in STATUS_ORDER}
        for k in keys:
            counts[k["status"]] += 1
        left_in = sum(1 for a in audit if a["side"] == "left" and a["window_class"] == "in_period" and a["usable"])
        right_in = sum(1 for a in audit if a["side"] == "right" and a["window_class"] == "in_period" and a["usable"])
        excluded = [a for a in audit if a["reason"] is not None]
        problems = [a for a in excluded if a["reason"] not in OUT_OF_SCOPE_REASONS]
        out["checks"][name] = {
            "left_label": r["left_label"],
            "right_label": r["right_label"],
            "window": json.loads(r["params_json"]),
            "run_status": run_status(counts, left_in, right_in, len(problems)),
            "status_counts": counts,
            "currency_summary": summary,
            "keys": keys,
            "excluded_lines": excluded,
            "audit": audit,
        }
    return out


def run_status(counts: dict, left_in_period: int, right_in_period: int, problems: int) -> str:
    """One word for the whole check. 'clean' needs every key matched and no problem lines.

    Equal totals alone never produce 'clean'.
    """
    if left_in_period == 0 or right_in_period == 0:
        return "incomplete_source"
    if any(counts[s] for s in EXCEPTION_STATUSES):
        return "exceptions"
    if problems:
        return "exceptions"
    if counts["timing"]:
        return "timing_only"
    return "clean"


def reconcile(checks: list[Check] | Check, db_path: str | Path = ":memory:") -> dict:
    """Convenience wrapper: run checks in a database and return the collected result."""
    if isinstance(checks, Check):
        checks = [checks]
    conn = connect(db_path)
    try:
        run_id = run_checks(conn, checks)
        return collect(conn, run_id)
    finally:
        conn.close()
