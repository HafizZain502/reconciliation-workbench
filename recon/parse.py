"""Parsing rules for identifiers, amounts, timestamps and CSV headers.

Every rule here is deliberately small so it can be ported line for line to
JavaScript (see docs/rules.md). Nothing in this module uses floats.
"""
from __future__ import annotations

import csv
import io
import re
from datetime import datetime, timezone

# Number of minor-unit digits per ISO 4217 currency. Anything else is rejected.
CURRENCY_EXPONENT = {
    "USD": 2,
    "EUR": 2,
    "GBP": 2,
    "PKR": 2,
    "JPY": 0,
    "KWD": 3,
}

UNKNOWN_TOKENS = {"", "na", "n/a", "null", "none", "unknown", "?"}

_AMOUNT_RE = re.compile(r"^([+-]?)(\d+)(?:\.(\d+))?$")


class HeaderError(ValueError):
    """Raised when a CSV header is missing a required field or maps two columns to one field."""


def normalize_key(raw: str | None) -> str:
    """Business key rule: trim, drop ONE leading '#', uppercase. Leading zeros are kept.

    '#1001' -> '1001', ' o-7 ' -> 'O-7', '00123' stays '00123'. Returns '' for a blank key.
    """
    if raw is None:
        return ""
    key = raw.strip()
    if key.startswith("#"):
        key = key[1:].strip()
    return key.upper()


def parse_amount(raw: str | None, currency: str) -> tuple[int | None, str | None]:
    """Parse a decimal string into integer minor units.

    Returns (minor_units, None) on success or (None, reason) when the amount is
    unknown or unusable. Unknown is never treated as zero; '0' and '0.00' are zero.
    """
    exponent = CURRENCY_EXPONENT.get(currency)
    if exponent is None:
        return None, "unknown_currency"
    text = "" if raw is None else raw.strip()
    if text.lower() in UNKNOWN_TOKENS:
        return None, "amount_unknown"
    match = _AMOUNT_RE.match(text)
    if not match:
        return None, "amount_unparseable"
    sign, whole, frac = match.group(1), match.group(2), match.group(3) or ""
    if len(frac) > exponent:
        return None, "amount_precision_exceeds_currency"
    minor = int(whole) * 10**exponent + (int(frac.ljust(exponent, "0")) if exponent else 0)
    return (-minor if sign == "-" else minor), None


def format_minor(minor: int | None, currency: str) -> str:
    """Inverse of parse_amount for display: 12345 USD -> '123.45'."""
    if minor is None:
        return ""
    exponent = CURRENCY_EXPONENT.get(currency, 2)
    sign = "-" if minor < 0 else ""
    value = abs(minor)
    if exponent == 0:
        return f"{sign}{value}"
    return f"{sign}{value // 10**exponent}.{value % 10**exponent:0{exponent}d}"


def parse_timestamp(raw: str | None) -> tuple[str | None, str | None]:
    """Parse an ISO 8601 timestamp WITH an offset into canonical UTC 'YYYY-MM-DDTHH:MM:SSZ'.

    A timestamp without an offset is rejected: guessing the zone is how midnight
    items end up in the wrong period.
    """
    text = "" if raw is None else raw.strip()
    if not text:
        return None, "timestamp_missing"
    if text.endswith("Z") or text.endswith("z"):
        text = text[:-1] + "+00:00"
    try:
        value = datetime.fromisoformat(text)
    except ValueError:
        return None, "timestamp_unparseable"
    if value.tzinfo is None:
        return None, "timestamp_without_offset"
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), None


def local_to_utc(local_wall: str, utc_offset_minutes: int) -> str:
    """Convert a local wall time 'YYYY-MM-DDTHH:MM' at a fixed offset to canonical UTC."""
    naive = datetime.fromisoformat(local_wall)
    epoch = naive.replace(tzinfo=timezone.utc).timestamp() - utc_offset_minutes * 60
    return datetime.fromtimestamp(epoch, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _norm_header(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.strip().lower()).strip("_")


def map_headers(headers: list[str], aliases: dict[str, list[str]], required: list[str]) -> dict[str, int]:
    """Map raw CSV headers to canonical fields through an explicit alias table.

    Raises HeaderError if two columns map to the same field (for example both
    'Amount' and 'amount_usd') or if a required field is absent.
    """
    lookup = {}
    for field, names in aliases.items():
        for name in [field, *names]:
            lookup[_norm_header(name)] = field
    found: dict[str, int] = {}
    for index, header in enumerate(headers):
        field = lookup.get(_norm_header(header))
        if field is None:
            continue
        if field in found:
            raise HeaderError(
                f"conflicting headers: {headers[found[field]]!r} and {header!r} both map to {field!r}"
            )
        found[field] = index
    missing = [field for field in required if field not in found]
    if missing:
        raise HeaderError(f"missing required field(s): {', '.join(missing)}")
    return found


def read_csv(text: str, aliases: dict[str, list[str]], required: list[str]) -> list[dict[str, str]]:
    """Read CSV text with every value kept as a string (no type inference).

    Each row also gets '_line': the physical line number where the row ends (header = 1).
    """
    reader = csv.reader(io.StringIO(text.lstrip("\ufeff")))
    header = next(reader, None)
    if not header:
        raise HeaderError("empty file")
    mapping = map_headers(header, aliases, required)
    out = []
    for row in reader:
        if not any(cell.strip() for cell in row):
            continue
        record = {field: (row[i] if i < len(row) else "") for field, i in mapping.items()}
        record["_line"] = reader.line_num
        out.append(record)
    return out
