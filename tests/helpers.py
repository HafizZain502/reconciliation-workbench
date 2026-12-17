"""Tiny builders so each test states its inputs in one readable line per row."""
from recon.engine import Check, Window, reconcile


def line(line_id, key, amount, ts="2026-11-15T12:00:00Z", currency="USD", **extra):
    return {"line_id": line_id, "key": key, "currency": currency, "amount": amount, "ts": ts, **extra}


def run(left, right, cutoff="2026-12-01T00:00", left_offset=0, right_offset=0, name="t"):
    check = Check(name, "left", "right", left, right,
                  Window("2026-11-01T00:00", cutoff, 7, left_offset, right_offset))
    return reconcile(check)["checks"][name]


def by_key(check):
    return {k["key"]: k for k in check["keys"]}


def statuses(check):
    return {k["key"]: k["status"] for k in check["keys"]}
