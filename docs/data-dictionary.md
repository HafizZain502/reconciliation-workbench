# Data dictionary

All data in this repository is fictional and produced by [`data/sample/generate.py`](../data/sample/generate.py).

## Inputs

Header names in the sample are deliberately not the canonical ones; the alias table in [`recon/workflow.py`](../recon/workflow.py) maps them.

### orders.csv

| Sample header | Field | Type | Notes |
|---|---|---|---|
| Order Number | `order_id` | text | Marketplace orders arrive as `#M5022`; store orders are zero-padded (`000723`) |
| Sales Channel | `channel` | text | `web`, `marketplace`, `store`. Not used for matching |
| Created At | `order_ts` | ISO 8601 with offset | UTC (`Z`) in the sample |
| Currency | `currency` | ISO 4217 | USD or EUR |
| Total | `order_total` | decimal text | Converted to integer cents |

### processor_events.csv

| Sample header | Field | Type | Notes |
|---|---|---|---|
| Transaction ID | `event_id` | text, 16 digits | Never converted to a number |
| Merchant Reference | `order_ref` | text | Order ID without the `#` |
| Type | `event_type` | text | `capture`, `refund`, `authorization` |
| Processed At | `event_ts` | ISO 8601 with offset | `+00:00` |
| Currency | `currency` | ISO 4217 | |
| Gross | `amount` | decimal text | Always positive; refunds are negated by the workflow |

### ledger_entries.csv

| Sample header | Field | Type | Notes |
|---|---|---|---|
| Journal Line | `entry_id` | text | `JE-00001`; one planted ID is reused |
| Reference | `order_ref` | text | |
| Processor Ref | `payment_ref` | text, 16 digits | Kept for tracing, not used for matching |
| GL Account | `account` | text | `4000-sales`, `4010-refunds` |
| Posted At | `posted_ts` | ISO 8601 with offset | `+05:00`, the ledger's reporting zone |
| Currency | `currency` | ISO 4217 | |
| Signed Amount | `amount` | decimal text | Negative for refunds; blank means unknown |

## Outputs

### exceptions.csv and key_results.csv

`key_results.csv` has every key; `exceptions.csv` has only keys that are not `matched` (timing items included, marked `needs_action = no`). Amounts are decimal text in the key's currency and blank when they cannot be computed.

| Column | Meaning |
|---|---|
| `check` | `orders_vs_captures` or `processor_vs_ledger` |
| `key` | Business key after the key rule |
| `currency` | Currency, or a comma list if the sides disagree |
| `status` | One of the eight statuses in [rules.md](rules.md) |
| `needs_action` | `yes` for every status except `matched` and `timing` |
| `left_in_period`, `right_in_period` | In-period totals per side |
| `gap` | Left minus right, in period |
| `left_late`, `right_late` | Totals of lines after the cutoff, within the lookahead window |
| `timing_explained` | Part of the gap cleared by late lines |
| `unexplained` | Part of the gap with no late line to clear it |
| `left_lines`, `right_lines` | Lines considered per side |
| `hint` | Suggestion that was not applied (leading zeros) |

### excluded_lines.csv

| Column | Meaning |
|---|---|
| `check`, `side`, `source_label` | Where the line came from |
| `row` | Physical line number in the source CSV (header is line 1) |
| `line_id`, `key`, `currency`, `amount`, `ts_utc` | The parsed line |
| `window` | `in_period`, `late`, `before_period`, `after_lookahead`, `unplaced` |
| `reason` | Why the line was set aside (see [rules.md](rules.md), step 4) |

### report.md

The same results in prose and tables for someone who will not open a CSV.

### data/playground/

`reconciliation.json` holds the exact inputs and expected outputs for the browser companion; `manifest.json` holds the generator version, content hashes and the headline expected results.
