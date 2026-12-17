# Larkfield Goods: November 2026 reconciliation (fictional data)

Run ID `c332dcdcbae5` (a hash of the inputs and parameters; an identical rerun produces the same ID and the same files).

## orders_vs_captures: orders vs processor captures

**Result: exceptions.** Period 2026-11-01T00:00 to 2026-12-01T00:00 local time (left UTC+0, right UTC+0); lines up to 7 days after the cutoff can explain timing differences.

### Totals in EUR

| Measure | Amount |
|---|---:|
| orders total | 419.01 EUR |
| processor captures total | 419.01 EUR |
| Net gap (left minus right) | 0.00 EUR |
| Explained by timing items | 0.00 EUR |
| Unexplained | 0.00 EUR |
| Not attributed (keys with unknown amounts, duplicates or currency issues) | 0.00 EUR |

### Totals in USD

| Measure | Amount |
|---|---:|
| orders total | 3691.65 USD |
| processor captures total | 3652.90 USD |
| Net gap (left minus right) | 38.75 USD |
| Explained by timing items | 18.75 USD |
| Unexplained | 20.00 USD |
| Not attributed (keys with unknown amounts, duplicates or currency issues) | 0.00 USD |

### Keys by status (42 keys)

| Status | Keys | Meaning |
|---|---:|---|
| matched | 40 | in-period amounts agree |
| timing | 1 | known timing item: the difference is cleared by a line just after the cutoff |
| amount_mismatch | 1 | amounts differ and late lines do not explain all of it |

### Keys that are not matched

| Key | Status | Gap | Timing | Unexplained | Note |
|---|---|---:|---:|---:|---|
| `W-10040` | amount_mismatch | 20.00 | 0.00 | 20.00 | USD |
| `W-10041` | timing | 18.75 | 18.75 | 0.00 | USD |

### Lines left out of the totals

| Side | CSV line | Line ID | Key | Reason |
|---|---:|---|---|---|
| processor captures | 19 | `4000000000000049` | `W-10035` | duplicate_id_exact_copy |

## processor_vs_ledger: processor net vs ledger

**Result: exceptions.** Period 2026-11-01T00:00 to 2026-12-01T00:00 local time (left UTC+0, right UTC+5); lines up to 7 days after the cutoff can explain timing differences.

### Totals in EUR

| Measure | Amount |
|---|---:|
| processor net total | 396.21 EUR |
| ledger total | 297.21 EUR |
| Net gap (left minus right) | 99.00 EUR |
| Explained by timing items | 0.00 EUR |
| Unexplained | 0.00 EUR |
| Not attributed (keys with unknown amounts, duplicates or currency issues) | 99.00 EUR |

### Totals in USD

| Measure | Amount |
|---|---:|
| processor net total | 3520.32 USD |
| ledger total | 3418.25 USD |
| Net gap (left minus right) | 102.07 USD |
| Explained by timing items | 44.50 USD |
| Unexplained | 27.49 USD |
| Not attributed (keys with unknown amounts, duplicates or currency issues) | 30.08 USD |

### Keys by status (42 keys)

| Status | Keys | Meaning |
|---|---:|---|
| matched | 33 | in-period amounts agree |
| timing | 2 | known timing item: the difference is cleared by a line just after the cutoff |
| missing_in_left | 1 | present on the right side only |
| missing_in_right | 2 | present on the left side only |
| amount_mismatch | 1 | amounts differ and late lines do not explain all of it |
| currency_mismatch | 1 | the sides use different currencies, so amounts are not compared |
| unknown_amount | 1 | at least one amount is blank or unusable, so the key cannot be called matched |
| ambiguous_duplicate | 1 | a row ID appears twice with different contents; neither copy is used |

### Keys that are not matched

| Key | Status | Gap | Timing | Unexplained | Note |
|---|---|---:|---:|---:|---|
| `000739` | missing_in_right | 43.10 | 0.00 | 43.10 | possible match if leading zeros were ignored: 739 |
| `739` | missing_in_left | -43.10 | 0.00 | -43.10 | possible match if leading zeros were ignored: 000739 |
| `M5038` | currency_mismatch |  |  |  | EUR,USD |
| `W-10031` | timing | -20.00 | -20.00 | 0.00 | USD |
| `W-10032` | timing | 64.50 | 64.50 | 0.00 | USD |
| `W-10033` | amount_mismatch | -12.50 | 0.00 | -12.50 | USD |
| `W-10034` | missing_in_right | 39.99 | 0.00 | 39.99 | USD |
| `W-10036` | ambiguous_duplicate |  |  |  | USD |
| `W-10037` | unknown_amount |  |  |  | USD |

### Lines left out of the totals

| Side | CSV line | Line ID | Key | Reason |
|---|---:|---|---|---|
| processor net | 19 | `4000000000000049` | `W-10035` | duplicate_id_exact_copy |
| processor net | 54 | `4000000000000057` | `W-10042` | event_type_not_reconciled (out of scope) |
| ledger | 20 | `JE-90036` | `W-10036` | duplicate_id_conflict |
| ledger | 23 | `JE-90036` | `W-10036` | duplicate_id_conflict |
| ledger | 32 | `JE-00048` | `W-10037` | amount_unknown |

## How to read this

- A zero net gap is not a clean result. Only `clean` means every key matched and no line was set aside.
- `timing` items are cleared by a line dated after the cutoff. Check that line exists next period.
- `unexplained` money has no late line to account for it. That is the number to investigate.
- Rules and their order are in docs/rules.md.
