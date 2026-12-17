"""The two demonstrations from the brief, with the answers worked out by hand.

Demonstration 1. A: O1 60, O2 40. B: O1 60, O3 40.
  Totals 100 vs 100, net gap 0. Keys: O1 shared and matched; O2 only in A; O3 only in B.

Demonstration 2. Processor (UTC) vs ledger (UTC+5), November.
  O4: capture 80.00 at 14:00Z, refund 20.00 at 19:30Z on 30 Nov. Ledger books the refund at
      19:40Z = 00:40 on 1 Dec local, so with a midnight cutoff it lands in December.
  O5: capture 50.00, refund 15.00. The ledger never books the refund.
  O6: 25.00 on both sides.
  Midnight cutoff: processor 80-20+50-15+25 = 120.00, ledger 80+50+25 = 155.00, gap -35.00.
    O4 is a timing item (-20.00), O5 is unexplained (-15.00).
  Cutoff 00:45 or later: the ledger refund (00:40) is inside, ledger 135.00, gap -15.00, all of it O5.
"""
import pytest

from recon.engine import reconcile
from recon.scenarios import late_refund, two_totals


def test_equal_totals_hide_two_exceptions():
    check = reconcile(two_totals())["checks"]["two_totals"]
    summary = check["currency_summary"]
    assert summary == [{"currency": "USD", "left_total": 10000, "right_total": 10000, "net_gap": 0,
                        "timing_explained": 0, "unexplained": 0, "not_attributed": 0}]
    keys = {k["key"]: k for k in check["keys"]}
    assert set(keys) == {"O1", "O2", "O3"}
    assert keys["O1"]["status"] == "matched"
    assert keys["O2"]["status"] == "missing_in_right" and keys["O2"]["unexplained"] == 4000
    assert keys["O3"]["status"] == "missing_in_left" and keys["O3"]["unexplained"] == -4000
    shared = [k for k in keys.values() if k["left_lines"] and k["right_lines"]]
    unmatched = [k for k in keys.values() if k["status"] != "matched"]
    assert len(shared) == 1 and len(unmatched) == 2
    # The whole point: a zero net gap is not a clean result.
    assert check["run_status"] == "exceptions"


def test_late_refund_with_midnight_cutoff_is_a_timing_item():
    check = reconcile(late_refund("2026-12-01T00:00"))["checks"]["late_refund"]
    assert check["currency_summary"] == [{"currency": "USD", "left_total": 12000, "right_total": 15500,
                                          "net_gap": -3500, "timing_explained": -2000, "unexplained": -1500,
                                          "not_attributed": 0}]
    keys = {k["key"]: k for k in check["keys"]}
    assert keys["O4"]["status"] == "timing"
    assert (keys["O4"]["gap"], keys["O4"]["right_late"], keys["O4"]["unexplained"]) == (-2000, -2000, 0)
    assert keys["O5"]["status"] == "amount_mismatch"
    assert (keys["O5"]["gap"], keys["O5"]["unexplained"]) == (-1500, -1500)
    assert keys["O6"]["status"] == "matched"


@pytest.mark.parametrize("cutoff, o4_status, ledger_total, net_gap, timing", [
    ("2026-12-01T00:00", "timing", 15500, -3500, -2000),
    ("2026-12-01T00:30", "timing", 15500, -3500, -2000),   # 00:40 booking still after the cutoff
    ("2026-12-01T00:45", "matched", 13500, -1500, 0),       # now inside the period
    ("2026-12-01T01:00", "matched", 13500, -1500, 0),
])
def test_adjustable_cutoff_leaves_only_the_missing_refund(cutoff, o4_status, ledger_total, net_gap, timing):
    check = reconcile(late_refund(cutoff))["checks"]["late_refund"]
    s = check["currency_summary"][0]
    assert (s["left_total"], s["right_total"], s["net_gap"], s["timing_explained"]) == (
        12000, ledger_total, net_gap, timing)
    assert s["unexplained"] == -1500  # the actual missing entry never goes away
    keys = {k["key"]: k["status"] for k in check["keys"]}
    assert keys == {"O4": o4_status, "O5": "amount_mismatch", "O6": "matched"}


def test_period_boundaries_are_computed_per_zone():
    # The same local cutoff is a different UTC instant on each side.
    window = late_refund().window
    assert window.bounds("left")[1] == "2026-12-01T00:00:00Z"
    assert window.bounds("right")[1] == "2026-11-30T19:00:00Z"
