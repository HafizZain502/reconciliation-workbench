"""Parsing rules. Expected values are written by hand, not computed by the code under test."""
import pytest

from recon.parse import (HeaderError, format_minor, local_to_utc, map_headers, normalize_key, parse_amount,
                         parse_timestamp, read_csv)


@pytest.mark.parametrize("raw, expected", [
    ("#1001", "1001"),
    ("  #1001 ", "1001"),
    ("##1001", "#1001"),      # only one leading '#' is removed
    ("00123", "00123"),       # leading zeros are kept
    ("o-7", "O-7"),
    ("", ""),
    (None, ""),
])
def test_key_rule(raw, expected):
    assert normalize_key(raw) == expected


@pytest.mark.parametrize("raw, currency, expected", [
    ("60", "USD", 6000),
    ("60.5", "USD", 6050),
    ("60.05", "USD", 6005),
    ("-20.00", "USD", -2000),
    ("+3.10", "USD", 310),
    ("0", "USD", 0),
    ("0.00", "USD", 0),
    ("1500", "JPY", 1500),
    ("1.234", "KWD", 1234),
    ("12345678901234.56", "USD", 1234567890123456),
])
def test_amounts_are_exact_integers(raw, currency, expected):
    assert parse_amount(raw, currency) == (expected, None)


@pytest.mark.parametrize("raw, currency, reason", [
    ("", "USD", "amount_unknown"),
    ("  ", "USD", "amount_unknown"),
    ("NULL", "USD", "amount_unknown"),
    ("n/a", "USD", "amount_unknown"),
    (None, "USD", "amount_unknown"),
    ("10.005", "USD", "amount_precision_exceeds_currency"),   # no silent rounding
    ("1500.5", "JPY", "amount_precision_exceeds_currency"),
    ("1,200.00", "USD", "amount_unparseable"),
    ("1e3", "USD", "amount_unparseable"),
    ("$5", "USD", "amount_unparseable"),
    ("5.00", "XYZ", "unknown_currency"),
])
def test_unknown_and_unusable_amounts_are_not_zero(raw, currency, reason):
    assert parse_amount(raw, currency) == (None, reason)


def test_float_trap_is_avoided():
    # 0.1 + 0.2 != 0.3 in binary floating point; in minor units it is exact.
    assert parse_amount("0.10", "USD")[0] + parse_amount("0.20", "USD")[0] == parse_amount("0.30", "USD")[0]


@pytest.mark.parametrize("minor, currency, text", [
    (6000, "USD", "60.00"), (-2000, "USD", "-20.00"), (5, "USD", "0.05"), (-5, "USD", "-0.05"),
    (1500, "JPY", "1500"), (1234, "KWD", "1.234"),
])
def test_format_minor(minor, currency, text):
    assert format_minor(minor, currency) == text


@pytest.mark.parametrize("raw, expected", [
    ("2026-11-30T19:30:00Z", "2026-11-30T19:30:00Z"),
    ("2026-12-01T00:40:00+05:00", "2026-11-30T19:40:00Z"),
    ("2026-11-30T19:30:00+00:00", "2026-11-30T19:30:00Z"),
    ("2026-11-30T14:00:00-05:00", "2026-11-30T19:00:00Z"),
])
def test_timestamps_to_utc(raw, expected):
    assert parse_timestamp(raw) == (expected, None)


@pytest.mark.parametrize("raw, reason", [
    ("2026-11-30T19:30:00", "timestamp_without_offset"),
    ("", "timestamp_missing"),
    ("30/11/2026 19:30", "timestamp_unparseable"),
])
def test_bad_timestamps(raw, reason):
    assert parse_timestamp(raw) == (None, reason)


def test_local_wall_time_to_utc():
    assert local_to_utc("2026-12-01T00:00", 300) == "2026-11-30T19:00:00Z"
    assert local_to_utc("2026-12-01T00:00", 0) == "2026-12-01T00:00:00Z"
    assert local_to_utc("2026-12-01T00:00", -300) == "2026-12-01T05:00:00Z"


ALIASES = {"order_id": ["order_number"], "amount": ["amount_usd", "gross"], "currency": []}


def test_header_aliases_are_case_and_punctuation_insensitive():
    assert map_headers(["Order Number", "Currency", "Gross"], ALIASES, ["order_id", "amount"]) == {
        "order_id": 0, "currency": 1, "amount": 2}


def test_conflicting_headers_are_rejected():
    with pytest.raises(HeaderError, match=r"conflicting headers: 'Amount' and 'Amount \(USD\)' both map to 'amount'"):
        map_headers(["order_id", "Amount", "Amount (USD)"], ALIASES, ["order_id", "amount"])


def test_missing_required_header_is_rejected():
    with pytest.raises(HeaderError, match="missing required field"):
        map_headers(["order_id", "currency"], ALIASES, ["order_id", "amount"])


def test_csv_values_stay_strings():
    text = "Order Number,Gross,Currency\n007,10.00,USD\n9007199254740993,5.00,USD\n#0042,1,USD\n"
    rows = read_csv(text, ALIASES, ["order_id", "amount"])
    assert [r["order_id"] for r in rows] == ["007", "9007199254740993", "#0042"]
    assert [r["_line"] for r in rows] == [2, 3, 4]


def test_sixteen_digit_reference_would_break_as_a_number():
    # Above 2**53 a float (and a JavaScript Number) cannot hold every integer:
    # two different 16-digit references collapse into one value. That is why IDs stay strings.
    assert float("9007199254740993") == float("9007199254740992")
    assert normalize_key("9007199254740993") != normalize_key("9007199254740992")
