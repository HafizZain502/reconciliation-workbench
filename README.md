# reconciliation-workbench

Reconcile orders, payment processor events and ledger entries with SQL and Python, and trace every difference to a row.

**Try it in your browser:** [would you sign off?](https://hafizzain502.github.io/analytics-playground/reconciliation/) (synthetic data, about a minute, no install).

**The question:** two reports agree to the cent. Would you sign off?

| Report A | | Report B | |
|---|---:|---|---:|
| O1 | 60.00 | O1 | 60.00 |
| O2 | 40.00 | O3 | 40.00 |
| **Total** | **100.00** | **Total** | **100.00** |

<details>
<summary>Make a prediction, then reveal the result</summary>

The net gap is zero, but only one key is shared. O2 is missing from B and O3 is missing from A. A zero total hides two exceptions that cancel out.

```text
$ python -m recon demo
1) Two reports that both total 100.00
  totals: report A 100.00 | report B 100.00 | net gap 0.00 = timing 0.00 + unexplained 0.00 + not attributed 0.00 USD
  O1     matched           gap    0.00  unexplained    0.00
  O2     missing_in_right  gap   40.00  unexplained   40.00
  O3     missing_in_left   gap  -40.00  unexplained  -40.00
  result: exceptions
```

The workbench never calls a result clean because totals agree. Each key has to agree on its own.

</details>

## A month of fictional data

The sample is one November for **Larkfield Goods**, an invented merchant with a web shop, a marketplace and a store: 42 orders, 59 processor events and 55 ledger lines. The processor reports in UTC. The ledger closes its month at midnight UTC+5.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/gap-breakdown-dark.svg">
  <img alt="Horizontal bar chart. The processor and the ledger differ by 102.07 USD for November. 44.50 USD is timing items cleared after the cutoff, 27.49 USD is unexplained, and 30.08 USD sits in rows that cannot be compared." src="assets/gap-breakdown-light.svg" width="720">
</picture>

| Processor net vs ledger, USD, November 2026 | Amount |
|---|---:|
| Processor net total | 3,520.32 |
| Ledger total | 3,418.25 |
| **Net gap** | **102.07** |
| Timing items: a refund booked at 00:40 local time on 1 December, and a capture booked at 02:10 | 44.50 |
| Unexplained: a ledger refund that was never booked (-12.50), a capture with no ledger entry (39.99), and an order whose reference lost its leading zeros (+43.10 and -43.10, which cancel) | 27.49 |
| Not attributed: a reused journal ID (110.00), a blank ledger amount (27.50), and a EUR order booked as 107.42 USD (its 99.00 EUR shows up as a separate EUR gap) | 30.08 |

33 of 42 orders match. The 9 that do not are listed with their reason in [`data/sample/output/exceptions.csv`](data/sample/output/exceptions.csv), and the full write-up is in [`data/sample/output/report.md`](data/sample/output/report.md). Note that the unexplained 27.49 is a net figure: the items behind it add up to 138.69 in absolute terms.

## Run it

Python 3.10 or newer. The workbench uses only the standard library (sqlite3, csv, and integer arithmetic instead of floats); pytest is needed for the tests.

```bash
python -m recon demo                              # the two demonstrations
python -m recon run                               # reconcile data/sample, write data/sample/output
python -m recon run --cutoff 2026-12-01T01:00     # move the reporting cutoff one hour later
python -m recon run --db build/recon.sqlite       # keep the SQLite tables to query afterwards

python -m pip install -r requirements.txt
python -m pytest -q
```

Optional, to rebuild the sample, the playground fixture and the chart:

```bash
python data/sample/generate.py
python scripts/export_playground.py
python -m pip install -r requirements-charts.txt && python scripts/make_chart.py
```

## The late refund

<details>
<summary>A partial refund after midnight, somewhere else</summary>

Order O4 is captured for 80.00. A 20.00 refund is processed at 19:30 UTC on 30 November. The ledger books it at 19:40 UTC, which is 00:40 on 1 December in its UTC+5 reporting zone. Order O5 has a 15.00 refund that the ledger never books.

| Ledger cutoff (local) | Processor | Ledger | Net gap | Timing | Unexplained |
|---|---:|---:|---:|---:|---:|
| 00:00 | 120.00 | 155.00 | -35.00 | -20.00 (O4) | -15.00 (O5) |
| 00:30 | 120.00 | 155.00 | -35.00 | -20.00 (O4) | -15.00 (O5) |
| 00:45 | 120.00 | 135.00 | -15.00 | 0.00 | -15.00 (O5) |
| 01:00 | 120.00 | 135.00 | -15.00 | 0.00 | -15.00 (O5) |

Moving the cutoff changes whether O4 is a timing item or a match. It never touches O5: a known timing item is cleared by a real line after the cutoff, and an actual missing entry is not.

</details>

<details>
<summary>Reveal the SQL that assigns a status</summary>

From [`sql/02_key_result.sql`](sql/02_key_result.sql). Lines are first summed per key and side, then compared. The first rule that applies wins.

```sql
CASE
    WHEN has_conflict = 1                                 THEN 'ambiguous_duplicate'
    WHEN has_unknown = 1                                  THEN 'unknown_amount'
    WHEN n_currencies > 1                                 THEN 'currency_mismatch'
    WHEN left_lines = 0                                   THEN 'missing_in_left'
    WHEN right_lines = 0                                  THEN 'missing_in_right'
    WHEN left_in = right_in                               THEN 'matched'
    WHEN left_in + left_late = right_in + right_late      THEN 'timing'
    ELSE 'amount_mismatch'
END AS status
```

</details>

## How it works

1. **Parse** ([`recon/parse.py`](recon/parse.py)). Headers are mapped through an explicit alias table, and two columns claiming the same field stop the run. Every value is read as text. Amounts become integer minor units using the currency's precision (USD 2, JPY 0, KWD 3), and over-precise amounts are rejected rather than rounded. Timestamps must carry an offset and are converted to UTC. IDs keep their leading zeros; one leading `#` is removed from keys.
2. **Stage** ([`recon/engine.py`](recon/engine.py)). Lines go into SQLite with a run ID that is a hash of the inputs and parameters. A rerun deletes and rewrites its own rows.
3. **Transform** ([`sql/`](sql/)). Each line is tagged as a duplicate or not, and as in-period, late or out of window. Lines are then aggregated per key before any comparison, each key gets one of eight statuses, and totals are split per currency into timing, unexplained and not attributed.
4. **Export** ([`recon/report.py`](recon/report.py)). The exceptions CSV, all key results, the excluded lines with their CSV line numbers, and a readable report.

The full rule set, written so it can be ported, is in [`docs/rules.md`](docs/rules.md). Also in `docs/`: the [metric definition](docs/metric-definition.md), a [source-to-target diagram](docs/source-to-target.md), the [data dictionary](docs/data-dictionary.md) and [what I would check before using this at work](docs/before-using-at-work.md).

## Tests

`python -m pytest -q` runs 85 tests. The expected values are worked out by hand in each test, not produced by the code under test. They cover:

- the two demonstrations above, including all four cutoffs;
- rounding (33.33 + 33.33 + 33.34 against 100.00; 0.10 + 0.20 against 0.30; a rejected 10.005 USD);
- duplicate row IDs, both exact copies and conflicting copies;
- `#` prefixes and zero-padded IDs, and 16-digit references that a float would merge;
- conflicting and missing CSV headers;
- unknown amounts against zero, and mixed currencies;
- a source with no rows in the period, and timestamps without an offset;
- idempotent reruns into the same database, and checked-in outputs that must match a fresh run.

CI ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)) runs the same tests on push and pull request with read-only permissions.

## Browser companion fixture

[`data/playground/reconciliation.json`](data/playground/reconciliation.json) holds the exact inputs and expected outputs for a static JavaScript version of these demonstrations, and [`data/playground/manifest.json`](data/playground/manifest.json) records the generator version, content hashes and the headline results. A test fails if either file drifts from the code.

## Data and scope

All data is fictional and generated by [`data/sample/generate.py`](data/sample/generate.py). The SQL is tested on SQLite 3 only. Fees, chargebacks, FX conversion and carry-forward of earlier timing items are not modelled; see [what I would check before using this at work](docs/before-using-at-work.md).

Built by [Zain Waheed](https://zainwaheed.com/) · [LinkedIn](https://www.linkedin.com/in/zn-waheed/)
