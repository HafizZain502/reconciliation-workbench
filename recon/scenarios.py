"""Small hand-written scenarios shared by the CLI demo, the tests and the playground fixture.

Inputs only. Expected answers live in tests/ (written by hand) and are exported to
data/playground/ by scripts/export_playground.py after the tests pass.
"""
from __future__ import annotations

from .engine import Check, Window

NOVEMBER = {"period_start": "2026-11-01T00:00", "lookahead_days": 7}


def two_totals() -> Check:
    """Report A: O1 = 60, O2 = 40. Report B: O1 = 60, O3 = 40. Both total 100."""
    a = [
        {"line_id": "A-1", "key": "O1", "currency": "USD", "amount": "60.00", "ts": "2026-11-10T09:00:00Z"},
        {"line_id": "A-2", "key": "O2", "currency": "USD", "amount": "40.00", "ts": "2026-11-12T09:00:00Z"},
    ]
    b = [
        {"line_id": "B-1", "key": "O1", "currency": "USD", "amount": "60.00", "ts": "2026-11-10T09:05:00Z"},
        {"line_id": "B-2", "key": "O3", "currency": "USD", "amount": "40.00", "ts": "2026-11-12T09:05:00Z"},
    ]
    return Check("two_totals", "report A", "report B", a, b,
                 Window(NOVEMBER["period_start"], "2026-12-01T00:00", NOVEMBER["lookahead_days"]))


LATE_REFUND_PROCESSOR = [
    # O4: captured 80.00, then partially refunded 20.00 at 19:30 UTC on 30 Nov (00:30 on 1 Dec at UTC+5).
    {"line_id": "4000123412340001", "key": "O4", "currency": "USD", "amount": "80.00", "ts": "2026-11-30T14:00:00Z"},
    {"line_id": "4000123412340002", "key": "O4", "currency": "USD", "amount": "-20.00", "ts": "2026-11-30T19:30:00Z"},
    # O5: captured 50.00, refunded 15.00. The ledger never books the refund.
    {"line_id": "4000123412340003", "key": "O5", "currency": "USD", "amount": "50.00", "ts": "2026-11-29T10:00:00Z"},
    {"line_id": "4000123412340004", "key": "O5", "currency": "USD", "amount": "-15.00", "ts": "2026-11-30T09:00:00Z"},
    # O6: a plain capture that matches.
    {"line_id": "4000123412340005", "key": "O6", "currency": "USD", "amount": "25.00", "ts": "2026-11-28T08:00:00Z"},
]
LATE_REFUND_LEDGER = [
    {"line_id": "JE-0001", "key": "O4", "currency": "USD", "amount": "80.00", "ts": "2026-11-30T14:05:00Z"},
    # Booked 19:40 UTC = 00:40 on 1 Dec in the ledger's UTC+5 reporting zone.
    {"line_id": "JE-0002", "key": "O4", "currency": "USD", "amount": "-20.00", "ts": "2026-11-30T19:40:00Z"},
    {"line_id": "JE-0003", "key": "O5", "currency": "USD", "amount": "50.00", "ts": "2026-11-29T10:10:00Z"},
    {"line_id": "JE-0004", "key": "O6", "currency": "USD", "amount": "25.00", "ts": "2026-11-28T08:30:00Z"},
]


def late_refund(cutoff: str = "2026-12-01T00:00") -> Check:
    """Processor reports in UTC, the ledger closes the month at midnight UTC+5."""
    return Check("late_refund", "processor (UTC)", "ledger (UTC+05:00)",
                 [dict(x) for x in LATE_REFUND_PROCESSOR], [dict(x) for x in LATE_REFUND_LEDGER],
                 Window(NOVEMBER["period_start"], cutoff, NOVEMBER["lookahead_days"],
                        left_offset_minutes=0, right_offset_minutes=300))


LATE_REFUND_CUTOFFS = ["2026-12-01T00:00", "2026-12-01T00:30", "2026-12-01T00:45", "2026-12-01T01:00"]
