"""Three-source workflow for a fictional merchant: orders, processor events and ledger entries.

Two checks are built from the three files:
  orders_vs_captures   order total            vs  sum of processor captures   (per order)
  processor_vs_ledger  captures minus refunds vs  signed ledger entries       (per order)
"""
from __future__ import annotations

from pathlib import Path

from .engine import Check, Window
from .parse import read_csv

ORDERS_ALIASES = {
    "order_id": ["order_number", "order_no", "order"],
    "channel": ["sales_channel"],
    "order_ts": ["created_at", "ordered_at", "order_time"],
    "currency": ["currency_code", "curr"],
    "order_total": ["total", "order_amount", "grand_total"],
}
ORDERS_REQUIRED = ["order_id", "order_ts", "currency", "order_total"]

PROCESSOR_ALIASES = {
    "event_id": ["transaction_id", "txn_id", "processor_ref"],
    "order_ref": ["order_id", "merchant_reference", "order_reference"],
    "event_type": ["type", "transaction_type"],
    "event_ts": ["processed_at", "event_time"],
    "currency": ["currency_code", "curr"],
    "amount": ["gross", "amount_usd", "gross_amount"],
}
PROCESSOR_REQUIRED = ["event_id", "order_ref", "event_type", "event_ts", "currency", "amount"]

LEDGER_ALIASES = {
    "entry_id": ["journal_id", "je_id", "journal_line"],
    "order_ref": ["order_id", "reference", "order_reference"],
    "payment_ref": ["processor_ref", "txn_ref"],
    "account": ["gl_account"],
    "posted_ts": ["posted_at", "booked_at", "posting_time"],
    "currency": ["currency_code", "curr"],
    "amount": ["signed_amount", "net_amount"],
}
LEDGER_REQUIRED = ["entry_id", "order_ref", "posted_ts", "currency", "amount"]

RECONCILED_EVENT_TYPES = {"capture", "refund"}


def negate(amount: str) -> str:
    """Flip the sign of a decimal string without converting it to a number."""
    text = amount.strip()
    if text.startswith("-"):
        return text[1:]
    if text.startswith("+"):
        return "-" + text[1:]
    return "-" + text if text else text


def build_checks(orders: list[dict], processor: list[dict], ledger: list[dict], *, period_start: str,
                 cutoff: str, lookahead_days: int = 7, orders_offset: int = 0,
                 processor_offset: int = 0, ledger_offset: int = 300) -> list[Check]:
    """Turn parsed rows (all strings) into the two engine checks."""
    order_lines = [
        {"line_id": r["order_id"], "key": r["order_id"], "currency": r["currency"],
         "amount": r["order_total"], "ts": r["order_ts"], "source_row": r.get("_line")}
        for r in orders
    ]
    captures, processor_lines = [], []
    for r in processor:
        event_type = r["event_type"].strip().lower()
        issue = None if event_type in RECONCILED_EVENT_TYPES else "event_type_not_reconciled"
        amount = negate(r["amount"]) if event_type == "refund" else r["amount"]
        line = {"line_id": r["event_id"], "key": r["order_ref"], "currency": r["currency"],
                "amount": amount, "ts": r["event_ts"], "source_row": r.get("_line")}
        if issue:
            line["issue"] = issue
        processor_lines.append(line)
        if event_type == "capture":
            captures.append(dict(line))
    ledger_lines = [
        {"line_id": r["entry_id"], "key": r["order_ref"], "currency": r["currency"],
         "amount": r["amount"], "ts": r["posted_ts"], "source_row": r.get("_line")}
        for r in ledger
    ]
    return [
        Check("orders_vs_captures", "orders", "processor captures", order_lines, captures,
              Window(period_start, cutoff, lookahead_days, orders_offset, processor_offset)),
        Check("processor_vs_ledger", "processor net", "ledger", processor_lines, ledger_lines,
              Window(period_start, cutoff, lookahead_days, processor_offset, ledger_offset)),
    ]


def load_sources(data_dir: str | Path) -> tuple[list[dict], list[dict], list[dict]]:
    data_dir = Path(data_dir)
    orders = read_csv((data_dir / "orders.csv").read_text(encoding="utf-8"), ORDERS_ALIASES, ORDERS_REQUIRED)
    processor = read_csv((data_dir / "processor_events.csv").read_text(encoding="utf-8"),
                         PROCESSOR_ALIASES, PROCESSOR_REQUIRED)
    ledger = read_csv((data_dir / "ledger_entries.csv").read_text(encoding="utf-8"), LEDGER_ALIASES, LEDGER_REQUIRED)
    return orders, processor, ledger
