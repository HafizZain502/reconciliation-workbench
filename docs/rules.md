# Matching rules

These are the only rules the workbench applies. They are written so that a JavaScript port can reproduce the outputs in [`data/playground/reconciliation.json`](../data/playground/reconciliation.json) exactly. The Python reference is [`recon/parse.py`](../recon/parse.py) for steps 1 to 3 and the SQL files in [`sql/`](../sql/) for steps 4 to 7.

A **check** compares a left source with a right source. Each input line has five strings: `line_id`, `key`, `currency`, `amount`, `ts`, plus an optional `issue` set by the caller. Nothing else is used for matching.

## 1. Parse each line

| Field | Rule | Port notes |
|---|---|---|
| `line_id` | Trim whitespace. Keep case and leading zeros. Blank gives the issue `line_id_missing`. | Keep as a string. |
| `key` | Trim, remove **one** leading `#`, trim again, uppercase. Leading zeros are kept. Blank gives `key_missing`. | `"#0042"` becomes `"0042"`, never `"42"`. |
| `currency` | Trim, uppercase. | |
| `amount` | See the amount rule below. | No floats anywhere. |
| `ts` | ISO 8601 **with** an offset (`Z`, `+05:00`, `-05:00`). Convert to UTC and write as `YYYY-MM-DDTHH:MM:SSZ`. No offset gives `timestamp_without_offset`; blank gives `timestamp_missing`; anything else unreadable gives `timestamp_unparseable`. | In JS, `new Date(s).toISOString()` adds milliseconds: drop the `.000`. Reject strings without an offset before calling `Date`, because `Date` reads them as local time. |

**Amount rule.** Exponents: USD 2, EUR 2, GBP 2, PKR 2, JPY 0, KWD 3. Any other currency gives `unknown_currency`.

1. Trim. If the lowercased text is one of `""`, `na`, `n/a`, `null`, `none`, `unknown`, `?`, the amount is **unknown** (`amount_unknown`). Unknown is not zero.
2. The text must match `^([+-]?)(\d+)(?:\.(\d+))?$`. Otherwise `amount_unparseable` (so `1,200.00`, `1e3` and `$5` are rejected).
3. If the fraction has more digits than the exponent allows, the result is `amount_precision_exceeds_currency`. Nothing is rounded.
4. Minor units = whole × 10^exponent + fraction padded on the right to the exponent. Apply the sign.

A line with an amount issue keeps its place in the period, but its amount is `null`.

A line gets a **fatal issue** if the caller set `issue`, or if it has `line_id_missing`, `key_missing` or a timestamp issue (checked in that order). A line with a fatal issue is reported but never placed or matched.

The **signature** of a line is `key|currency|amount|ts_utc`, where `amount` is the minor-unit integer, or `?<amount_issue>:<trimmed raw amount>` when the amount is null.

## 2. Window

The period is given in local wall time: `period_start` (inclusive) and `cutoff` (exclusive), plus `lookahead_days`. Each side has a fixed UTC offset in minutes (`left_offset_minutes`, `right_offset_minutes`). For each side:

- `start_utc` = `period_start` minus the offset
- `cutoff_utc` = `cutoff` minus the offset
- `lookahead_end_utc` = (`cutoff` + `lookahead_days` days) minus the offset

Example: a cutoff of `2026-12-01T00:00` at +300 minutes is `2026-11-30T19:00:00Z`. Offsets are fixed. Daylight-saving zones are out of scope; pass the offset that applies to the period.

Window class for a line without a fatal issue, comparing canonical UTC strings:

| Condition | Class |
|---|---|
| `ts_utc < start_utc` | `before_period` |
| `ts_utc < cutoff_utc` | `in_period` |
| `ts_utc < lookahead_end_utc` | `late` |
| otherwise | `after_lookahead` |

Lines with a fatal issue get `unplaced`.

## 3. Duplicate row IDs

Within one side of one check, group the lines without fatal issues by `line_id`:

- If the group has more than one distinct signature, every line in it is `duplicate_conflict`. None of them is used, even if their amounts would add up.
- Otherwise the first line (lowest position) is `unique`; the rest are `duplicate_exact` and are dropped.
- Lines with fatal issues get `not_checked`.

The same `line_id` on the left and on the right is not a duplicate.

## 4. Line reason and usability

`usable` = `unique` and window in (`in_period`, `late`) and amount not null.

`reason` is the first that applies: the fatal issue; `duplicate_id_conflict`; `duplicate_id_exact_copy`; `before_period`; `after_lookahead`; the amount issue; otherwise `null`.

## 5. Aggregate per key, then compare

The **key universe** is every key that has at least one line with window `in_period` and dup class `unique` or `duplicate_conflict`, on either side.

For each key in the universe, take its lines on both sides with window `in_period` or `late` and dup class `unique` or `duplicate_conflict`, and compute:

- `left_lines`, `right_lines`: number of those lines per side
- `left_in`, `right_in`: sum of amounts of `unique` + `in_period` lines per side (nulls ignored, empty sum = 0)
- `left_late`, `right_late`: the same for `late` lines
- `has_conflict`: any line is `duplicate_conflict`
- `has_unknown`: any `unique` line has a null amount
- `currencies`: distinct currencies, sorted and joined with `,`

The status is the **first** rule that applies:

| # | Status | Rule |
|---|---|---|
| 1 | `ambiguous_duplicate` | `has_conflict` |
| 2 | `unknown_amount` | `has_unknown` |
| 3 | `currency_mismatch` | more than one currency |
| 4 | `missing_in_left` | `left_lines = 0` |
| 5 | `missing_in_right` | `right_lines = 0` |
| 6 | `matched` | `left_in = right_in` |
| 7 | `timing` | `left_in + left_late = right_in + right_late` |
| 8 | `amount_mismatch` | everything else |

Amount columns per key:

| Status | `gap` | `timing_explained` | `unexplained` |
|---|---|---|---|
| 1 to 3 | null (all six amount columns are null) | null | null |
| `missing_in_left`, `missing_in_right` | `left_in - right_in` | 0 | `gap` |
| `matched` | 0 | 0 | 0 |
| `timing` | `left_in - right_in` | `gap` | 0 |
| `amount_mismatch` | `left_in - right_in` | `gap - unexplained` | `(left_in + left_late) - (right_in + right_late)` |

## 6. Hints (reported, never applied)

For a key with status `missing_in_left` or `missing_in_right`, if a key with the opposite missing status in the same check is different but equal after stripping leading `0` characters from both, set `hint` to `possible match if leading zeros were ignored: <other keys joined with ,>`. The keys stay unmatched.

## 7. Totals and run status

Per currency, `left_total` and `right_total` are sums of `usable` + `in_period` lines. `net_gap = left_total - right_total`. `timing_explained` and `unexplained` are summed over keys whose currency is that single currency and whose amounts are not null. `not_attributed = net_gap - timing_explained - unexplained`. Currencies are never added together. Summaries list only currencies that have at least one usable in-period line.

`run_status`, first that applies:

1. `incomplete_source`: one side has no usable in-period line (for example a missing period).
2. `exceptions`: any key has a status other than `matched` or `timing`, or any line has a reason other than `before_period`, `after_lookahead` or `event_type_not_reconciled`.
3. `timing_only`: some keys are `timing`.
4. `clean`.

Equal totals never produce `clean` on their own.

## Workflow-only rules (Python side, not needed in the playground)

- **CSV headers** are matched through an explicit alias table per source ([`recon/workflow.py`](../recon/workflow.py)), after lowercasing and replacing runs of non-alphanumerics with `_`. Two columns that map to the same field (for example `Amount` and `Amount (USD)`) stop the run with an error, as does a missing required field. CSV values are always read as strings.
- **Processor events** of type `refund` are negated by flipping the sign of the text. Types other than `capture` and `refund` get the issue `event_type_not_reconciled`.
- **Run ID** is the first 12 hex characters of the SHA-256 of the inputs and parameters. A rerun with the same inputs deletes and rewrites its own rows, so results never pile up.

## Why IDs stay strings

`9007199254740993` and `9007199254740992` are different 16-digit references, but both become the same float (and the same JavaScript `Number`). Any port must keep IDs and keys as strings end to end.
