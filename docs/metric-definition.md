# Metric definition

## What the workbench measures

For one reporting period, and for each business key (an order), it compares what one system says happened with what another system recorded. Then it sorts the difference into three buckets that need different actions.

| Measure | Definition | Unit |
|---|---|---|
| **In-period amount** (per key, per side) | Sum of usable lines dated on or after the period start and before the cutoff, in that side's reporting zone | Integer minor units of one currency |
| **Gap** | Left in-period amount minus right in-period amount | Minor units |
| **Timing explained** | The part of the gap that is cleared by lines dated after the cutoff but within the lookahead window (7 days by default) | Minor units |
| **Unexplained** | Gap left after including those late lines: `(left_in + left_late) - (right_in + right_late)` | Minor units |
| **Not attributed** | Net gap minus timing minus unexplained. This is money in keys that cannot be compared: conflicting duplicate IDs, unknown amounts or currency mismatches | Minor units |
| **Keys by status** | Count of keys in each of the eight statuses in [rules.md](rules.md) | Keys |

The two checks in the three-source workflow are:

| Check | Left | Right | Grain |
|---|---|---|---|
| `orders_vs_captures` | Order total from the order system | Sum of processor captures | One row per order ID |
| `processor_vs_ledger` | Captures minus refunds from the processor | Signed ledger entries | One row per order reference |

## Decisions built into the definition

- **Aggregate first, then join.** An order with two partial captures and two refunds becomes one number per side before anything is compared. Joining raw lines would multiply rows.
- **Equal totals are not a match.** A key is only `matched` when its own amounts agree. The run is only `clean` when every key matches and no line was set aside.
- **Time belongs to the source.** Each side decides its period with its own timestamp in its own reporting zone. A refund at 19:30 UTC on 30 November is November for a processor that reports in UTC and December for a ledger that closes at midnight UTC+5.
- **Timing needs evidence.** A difference is a timing item only if a line after the cutoff actually clears it. A difference with no such line is unexplained, however plausible a delay sounds.
- **Unknown is not zero.** A blank amount stops the key from matching. Zero is a real value and can match.
- **No conversion.** Each currency is reconciled separately. A key booked in two currencies is a `currency_mismatch` and is not converted.

## What it does not measure

- Whether the order amount itself is right (prices, tax, discounts).
- Fees deducted by the processor. A payout file would need a fourth source.
- Items carried over from the previous period. Lines before the period start are reported as `before_period` and ignored, so an opening timing item from October would show up as a November difference. A real close would carry those forward.
