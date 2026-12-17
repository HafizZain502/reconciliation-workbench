"""Deterministic generator for the fictional merchant sample (stdlib only).

    python data/sample/generate.py            # rewrites the three CSVs next to this file

The merchant, "Larkfield Goods", is invented. It sells through a web shop, a
marketplace and one physical store in November 2026. Most orders reconcile; a
fixed list of planted issues (see PLANTED) gives the workbench something to find.
The pseudo-random numbers come from a small linear congruential generator so the
output does not depend on Python's random module across versions.
"""
from __future__ import annotations

import csv
import io
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

GENERATOR_VERSION = "1.0.0"
SEED = 20261130
HERE = Path(__file__).resolve().parent
PKT = timezone(timedelta(hours=5))

# What the sample is meant to contain, in plain words. The README and tests rely on this list.
PLANTED = [
    "W-10031: partial refund at 19:30 UTC on 30 Nov, booked 00:40 on 1 Dec in the UTC+5 ledger (timing)",
    "W-10032: order at 21:00 UTC on 30 Nov, ledger books the capture at 02:10 on 1 Dec UTC+5 (timing)",
    "W-10033: 12.50 refund paid by the processor, never booked in the ledger (amount mismatch)",
    "W-10034: capture with no ledger entry at all (missing in ledger)",
    "W-10035: processor export repeats one capture row exactly (duplicate copy dropped, order still matches)",
    "W-10036: two different ledger lines share journal ID JE-90036 (ambiguous duplicate)",
    "W-10037: ledger amount left blank (unknown amount, not zero)",
    "M5038: EUR order booked in USD in the ledger (currency mismatch)",
    "000739: store order whose ledger reference lost its leading zeros as 739 (unmatched on both sides, hint only)",
    "W-10040: order total 120.00, processor captured 100.00 (under-captured)",
    "W-10041: order at 23:50 UTC on 30 Nov, captured 00:20 UTC on 1 Dec (timing in orders vs captures)",
    "W-10042: authorization event in the processor file (excluded: not a money movement)",
]


class Lcg:
    """Numerical Recipes LCG. Deterministic and trivial to port."""

    def __init__(self, seed: int) -> None:
        self.state = seed & 0xFFFFFFFF

    def next(self) -> int:
        self.state = (1664525 * self.state + 1013904223) & 0xFFFFFFFF
        return self.state

    def between(self, low: int, high: int) -> int:
        return low + self.next() % (high - low + 1)


def money(minor: int) -> str:
    return f"{minor // 100}.{minor % 100:02d}"


def iso_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def iso_offset(dt: datetime, tz: timezone) -> str:
    return dt.astimezone(tz).isoformat()


def build() -> tuple[list[list[str]], list[list[str]], list[list[str]]]:
    rng = Lcg(SEED)
    orders: list[list[str]] = []
    processor: list[list[str]] = []
    ledger: list[list[str]] = []
    event_no = [0]
    je_no = [0]

    def event_id() -> str:
        event_no[0] += 1
        return f"4000{event_no[0]:012d}"  # 16-digit processor reference

    def je_id() -> str:
        je_no[0] += 1
        return f"JE-{je_no[0]:05d}"

    def add_event(order_ref, kind, ts, currency, minor, *, book=True, book_delay_min=None,
                  ledger_ref=None, ledger_currency=None, ledger_amount=None, ledger_id=None):
        eid = event_id()
        processor.append([eid, order_ref, kind, iso_offset(ts, timezone.utc), currency, money(minor)])
        if not book or kind not in ("capture", "refund"):
            return eid
        delay = book_delay_min if book_delay_min is not None else rng.between(2, 25)
        posted = ts + timedelta(minutes=delay)
        signed = minor if kind == "capture" else -minor
        amount_text = ledger_amount if ledger_amount is not None else (
            money(signed) if signed >= 0 else "-" + money(-signed))
        ledger.append([
            ledger_id or je_id(), ledger_ref or order_ref, eid,
            "4000-sales" if kind == "capture" else "4010-refunds",
            iso_offset(posted, PKT), ledger_currency or currency, amount_text,
        ])
        return eid

    start = datetime(2026, 11, 1, 6, 0, tzinfo=timezone.utc)
    # 30 ordinary orders across three channels.
    for i in range(1, 31):
        channel = ("web", "marketplace", "store")[i % 3]
        if channel == "web":
            ref = f"W-{10000 + i}"
        elif channel == "marketplace":
            ref = f"M{5000 + i}"
        else:
            ref = f"{700 + i:06d}"  # store system pads to six digits
        currency = "EUR" if channel == "marketplace" and i % 2 == 0 else "USD"
        ts = start + timedelta(hours=rng.between(0, 26 * 24), minutes=rng.between(0, 59))
        total = rng.between(1200, 24000)
        order_id_text = f"#{ref}" if channel == "marketplace" else ref  # marketplace export prefixes '#'
        orders.append([order_id_text, channel, iso_utc(ts), currency, money(total)])
        cap_ts = ts + timedelta(minutes=rng.between(1, 30))
        if i % 5 == 0:  # partial captures: two shipments
            first = total * 60 // 100
            add_event(ref, "capture", cap_ts, currency, first)
            add_event(ref, "capture", cap_ts + timedelta(days=2), currency, total - first)
        else:
            add_event(ref, "capture", cap_ts, currency, total)
        if i % 7 == 0:  # one or two refunds
            add_event(ref, "refund", cap_ts + timedelta(days=1), currency, total // 4)
            if i % 14 == 0:
                add_event(ref, "refund", cap_ts + timedelta(days=2), currency, total // 10)

    # Planted cases.
    def order(ref, ts, currency, total, channel="web", order_id_text=None):
        orders.append([order_id_text or ref, channel, iso_utc(ts), currency, money(total)])

    t = datetime(2026, 11, 30, 14, 0, tzinfo=timezone.utc)
    order("W-10031", t - timedelta(minutes=5), "USD", 8000)
    add_event("W-10031", "capture", t, "USD", 8000, book_delay_min=5)
    add_event("W-10031", "refund", datetime(2026, 11, 30, 19, 30, tzinfo=timezone.utc), "USD", 2000,
              book_delay_min=10)

    t = datetime(2026, 11, 30, 21, 0, tzinfo=timezone.utc)
    order("W-10032", t, "USD", 6450)
    add_event("W-10032", "capture", t + timedelta(minutes=2), "USD", 6450, book_delay_min=8)

    t = datetime(2026, 11, 22, 10, 0, tzinfo=timezone.utc)
    order("W-10033", t, "USD", 5000)
    add_event("W-10033", "capture", t + timedelta(minutes=3), "USD", 5000)
    add_event("W-10033", "refund", t + timedelta(days=3), "USD", 1250, book=False)

    t = datetime(2026, 11, 18, 16, 0, tzinfo=timezone.utc)
    order("W-10034", t, "USD", 3999)
    add_event("W-10034", "capture", t + timedelta(minutes=4), "USD", 3999, book=False)

    t = datetime(2026, 11, 12, 11, 0, tzinfo=timezone.utc)
    order("W-10035", t, "USD", 7425)
    add_event("W-10035", "capture", t + timedelta(minutes=6), "USD", 7425)
    processor.append(list(processor[-1]))  # exact repeated row in the export

    t = datetime(2026, 11, 15, 9, 0, tzinfo=timezone.utc)
    order("W-10036", t, "USD", 11000)
    add_event("W-10036", "capture", t + timedelta(minutes=2), "USD", 6000, ledger_id="JE-90036")
    add_event("W-10036", "capture", t + timedelta(days=1), "USD", 5000, ledger_id="JE-90036")

    t = datetime(2026, 11, 20, 13, 0, tzinfo=timezone.utc)
    order("W-10037", t, "USD", 2750)
    add_event("W-10037", "capture", t + timedelta(minutes=2), "USD", 2750, ledger_amount="")

    t = datetime(2026, 11, 9, 8, 0, tzinfo=timezone.utc)
    order("M5038", t, "EUR", 9900, channel="marketplace", order_id_text="#M5038")
    add_event("M5038", "capture", t + timedelta(minutes=2), "EUR", 9900, ledger_currency="USD",
              ledger_amount="107.42")

    t = datetime(2026, 11, 25, 17, 0, tzinfo=timezone.utc)
    order("000739", t, "USD", 4310, channel="store")
    add_event("000739", "capture", t + timedelta(minutes=1), "USD", 4310, ledger_ref="739")

    t = datetime(2026, 11, 26, 12, 0, tzinfo=timezone.utc)
    order("W-10040", t, "USD", 12000)
    add_event("W-10040", "capture", t + timedelta(minutes=2), "USD", 10000)

    t = datetime(2026, 11, 30, 23, 50, tzinfo=timezone.utc)
    order("W-10041", t, "USD", 1875)
    add_event("W-10041", "capture", t + timedelta(minutes=30), "USD", 1875)

    t = datetime(2026, 11, 27, 15, 0, tzinfo=timezone.utc)
    order("W-10042", t, "USD", 2200)
    add_event("W-10042", "authorization", t, "USD", 2200, book=False)
    add_event("W-10042", "capture", t + timedelta(hours=1), "USD", 2200)

    orders.sort(key=lambda r: (r[2], r[0]))
    processor.sort(key=lambda r: (r[3], r[0]))
    ledger.sort(key=lambda r: (r[4], r[0]))
    return orders, processor, ledger


HEADERS = {
    "orders.csv": ["Order Number", "Sales Channel", "Created At", "Currency", "Total"],
    "processor_events.csv": ["Transaction ID", "Merchant Reference", "Type", "Processed At", "Currency", "Gross"],
    "ledger_entries.csv": ["Journal Line", "Reference", "Processor Ref", "GL Account", "Posted At", "Currency",
                           "Signed Amount"],
}


def render() -> dict[str, str]:
    orders, processor, ledger = build()
    out = {}
    for name, rows in (("orders.csv", orders), ("processor_events.csv", processor), ("ledger_entries.csv", ledger)):
        buf = io.StringIO()
        writer = csv.writer(buf, lineterminator="\n")
        writer.writerow(HEADERS[name])
        writer.writerows(rows)
        out[name] = buf.getvalue()
    return out


def main(target: Path = HERE) -> None:
    for name, text in render().items():
        (target / name).write_text(text, encoding="utf-8")
        print(f"wrote {target / name} ({text.count(chr(10)) - 1} rows)")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else HERE)
