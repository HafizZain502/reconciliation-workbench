"""Edge cases named in the brief. Each test writes its own small input and its own expected answer."""
from helpers import by_key, line, run, statuses
from recon.engine import Check, Window, connect, collect, run_checks


# Rounding ---------------------------------------------------------------------------------------

def test_split_amounts_add_up_exactly():
    left = [line("a1", "R1", "33.33"), line("a2", "R1", "33.33"), line("a3", "R1", "33.34")]
    right = [line("b1", "R1", "100.00")]
    check = run(left, right)
    assert by_key(check)["R1"]["status"] == "matched"
    assert check["currency_summary"][0]["left_total"] == 10000


def test_decimal_trap_values_match():
    left = [line("a1", "R2", "0.10"), line("a2", "R2", "0.20")]
    right = [line("b1", "R2", "0.30")]
    assert statuses(run(left, right)) == {"R2": "matched"}


def test_over_precise_amount_is_not_rounded_into_a_match():
    left = [line("a1", "R3", "10.005")]
    right = [line("b1", "R3", "10.01")]
    check = run(left, right)
    assert by_key(check)["R3"]["status"] == "unknown_amount"
    assert check["excluded_lines"][0]["reason"] == "amount_precision_exceeds_currency"


def test_one_cent_difference_is_reported():
    check = run([line("a1", "R4", "19.99")], [line("b1", "R4", "20.00")])
    k = by_key(check)["R4"]
    assert (k["status"], k["gap"], k["unexplained"]) == ("amount_mismatch", -1, -1)


# Duplicate IDs ----------------------------------------------------------------------------------

def test_exact_duplicate_row_is_dropped_once_and_audited():
    left = [line("E1", "D1", "50.00"), line("E1", "D1", "50.00")]
    right = [line("L1", "D1", "50.00")]
    check = run(left, right)
    assert by_key(check)["D1"]["status"] == "matched"
    assert check["currency_summary"][0]["left_total"] == 5000
    assert [(a["seq"], a["reason"]) for a in check["excluded_lines"]] == [(2, "duplicate_id_exact_copy")]
    assert check["run_status"] == "exceptions"  # a dropped row still needs a look


def test_conflicting_duplicate_id_is_ambiguous_and_unused():
    left = [line("E2", "D2", "30.00")]
    right = [line("L2", "D2", "10.00"), line("L2", "D2", "20.00")]
    check = run(left, right)
    k = by_key(check)["D2"]
    assert k["status"] == "ambiguous_duplicate"
    assert k["gap"] is None and k["unexplained"] is None
    # Neither copy reaches the totals, even though 10 + 20 would equal 30.
    assert check["currency_summary"][0]["right_total"] == 0
    assert check["currency_summary"][0]["not_attributed"] == 3000
    assert sorted(a["reason"] for a in check["excluded_lines"]) == ["duplicate_id_conflict"] * 2


def test_same_row_id_on_different_sides_is_not_a_duplicate():
    check = run([line("X1", "D3", "5.00")], [line("X1", "D3", "5.00")])
    assert statuses(check) == {"D3": "matched"} and check["excluded_lines"] == []


# '#' and leading zeros ------------------------------------------------------------------------

def test_hash_prefix_is_removed_by_the_key_rule():
    check = run([line("a", "#1001", "12.00")], [line("b", "1001", "12.00")])
    assert statuses(check) == {"1001": "matched"}


def test_leading_zeros_are_kept_and_only_hinted():
    check = run([line("a", "000739", "43.10")], [line("b", "739", "43.10")])
    keys = by_key(check)
    assert keys["000739"]["status"] == "missing_in_right"
    assert keys["739"]["status"] == "missing_in_left"
    assert keys["000739"]["hint"] == "possible match if leading zeros were ignored: 739"
    assert keys["739"]["hint"] == "possible match if leading zeros were ignored: 000739"


def test_zero_prefixed_keys_that_are_equal_match():
    assert statuses(run([line("a", "0042", "1.00")], [line("b", "#0042", "1.00")])) == {"0042": "matched"}


# 16-digit references ---------------------------------------------------------------------------

def test_sixteen_digit_references_differing_in_last_digit_do_not_match():
    left = [line("a", "9007199254740993", "10.00")]
    right = [line("b", "9007199254740992", "10.00")]
    check = run(left, right)
    assert statuses(check) == {"9007199254740992": "missing_in_left", "9007199254740993": "missing_in_right"}


def test_sixteen_digit_row_ids_survive_the_database():
    check = run([line("4000123412341234", "K1", "1.00")], [line("4000123412341235", "K1", "1.00")])
    ids = [a["line_id"] for a in check["audit"]]
    assert ids == ["4000123412341234", "4000123412341235"]


# Unknown versus zero ---------------------------------------------------------------------------

def test_blank_amount_is_unknown_not_zero():
    check = run([line("a", "U1", "0.00")], [line("b", "U1", "")])
    assert statuses(check) == {"U1": "unknown_amount"}
    assert check["excluded_lines"][0]["reason"] == "amount_unknown"


def test_zero_matches_zero():
    check = run([line("a", "U2", "0")], [line("b", "U2", "0.00")])
    assert statuses(check) == {"U2": "matched"}
    assert check["run_status"] == "clean"


# Mixed currency -------------------------------------------------------------------------------

def test_currency_mismatch_is_never_converted():
    check = run([line("a", "C1", "99.00", currency="EUR")], [line("b", "C1", "107.42", currency="USD")])
    k = by_key(check)["C1"]
    assert (k["status"], k["currencies"], k["gap"]) == ("currency_mismatch", "EUR,USD", None)
    totals = {s["currency"]: (s["left_total"], s["right_total"]) for s in check["currency_summary"]}
    assert totals == {"EUR": (9900, 0), "USD": (0, 10742)}


def test_totals_are_kept_per_currency():
    left = [line("a", "C2", "10.00", currency="EUR"), line("b", "C3", "1500", currency="JPY")]
    right = [line("c", "C2", "10.00", currency="EUR"), line("d", "C3", "1500", currency="JPY")]
    check = run(left, right)
    assert statuses(check) == {"C2": "matched", "C3": "matched"}
    assert [(s["currency"], s["left_total"]) for s in check["currency_summary"]] == [("EUR", 1000), ("JPY", 1500)]


# Missing periods -------------------------------------------------------------------------------

def test_source_with_no_rows_in_period_is_incomplete_not_unmatched():
    left = [line("a", "P1", "10.00", ts="2026-11-05T10:00:00Z")]
    right = [line("b", "P1", "10.00", ts="2026-10-05T10:00:00Z")]  # October only
    check = run(left, right)
    assert check["run_status"] == "incomplete_source"
    assert check["excluded_lines"][0]["reason"] == "before_period"


def test_line_after_lookahead_does_not_explain_a_gap():
    left = [line("a", "P2", "10.00", ts="2026-11-29T10:00:00Z")]
    right = [line("b", "P2", "10.00", ts="2026-12-20T10:00:00Z")]  # 19 days late, window is 7
    check = run(left, right)
    assert statuses(check) == {"P2": "missing_in_right"}


def test_timestamp_without_offset_is_not_guessed():
    check = run([line("a", "P3", "10.00", ts="2026-11-29T10:00:00")], [line("b", "P3", "10.00")])
    assert check["run_status"] == "incomplete_source"
    assert check["excluded_lines"][0]["reason"] == "timestamp_without_offset"


# Idempotent reruns ------------------------------------------------------------------------------

def _check():
    return Check("idem", "left", "right",
                 [line("a", "I1", "10.00"), line("b", "I2", "5.00")],
                 [line("c", "I1", "10.00")], Window("2026-11-01T00:00", "2026-12-01T00:00"))


def test_rerun_into_the_same_database_replaces_rows(tmp_path):
    db = tmp_path / "recon.sqlite"
    conn = connect(db)
    first = run_checks(conn, [_check()])
    counts_first = {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                    for t in ("staged_line", "line_audit", "key_result", "currency_summary")}
    result_first = collect(conn, first)
    second = run_checks(conn, [_check()])
    counts_second = {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                     for t in ("staged_line", "line_audit", "key_result", "currency_summary")}
    assert first == second
    assert counts_first == counts_second == {"staged_line": 3, "line_audit": 3, "key_result": 2,
                                             "currency_summary": 1}
    assert collect(conn, second) == result_first
    conn.close()


def test_different_inputs_get_a_different_run_id(tmp_path):
    conn = connect(tmp_path / "recon.sqlite")
    a = run_checks(conn, [_check()])
    changed = _check()
    changed.window = Window("2026-11-01T00:00", "2026-12-01T01:00")
    b = run_checks(conn, [changed])
    assert a != b
    assert conn.execute("SELECT COUNT(DISTINCT run_id) FROM key_result").fetchone()[0] == 2
    conn.close()

