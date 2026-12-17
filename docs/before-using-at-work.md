# What I would check before using this at work

This is a teaching-sized workbench on fictional data. Before pointing anything like it at real money, I would want answers to these.

## Sources

- **Who owns each extract, and is it complete?** Row counts and control totals from the source system, per day, before matching anything. A missing day looks exactly like a missing payment.
- **Which timestamp defines the period?** Created, authorized, captured, settled and posted are all different. Pick one per source and write it down.
- **What zone does each system close its books in, and does it observe daylight saving?** This workbench uses fixed offsets. Real zones need a proper time-zone library and tests around the change dates.
- **Are IDs stable?** Processors re-issue references on retries; ledgers sometimes post one journal for many orders. Confirm the grain before choosing the key.

## Matching rules

- **Agree the key rule with finance.** Stripping `#` is safe here because the marketplace adds it. Stripping leading zeros is not, so the tool only hints. Every normalisation should be a written decision.
- **Many-to-one postings.** A ledger that books a daily batch total cannot be matched per order. It needs a batch key or a separate aggregate check.
- **Fees, chargebacks, FX and payouts.** None are modelled. Each one is another source and another rule.
- **Tolerance.** This tool has none: one cent is a mismatch. If the business wants a tolerance, it should be explicit, small and reported.

## Operations

- **Carry-forward.** Timing items from last period must be tracked until they clear, or they become this period's mystery.
- **Who signs off?** The output should go to a named reviewer with a deadline, and the decision should be logged.
- **Access and privacy.** Payment data usually includes personal data. Extracts need access control, retention limits and no copies in personal folders.
- **Run it on a known month first.** Reconcile a period that finance already closed by hand and compare line by line before trusting it on an open one.
- **Database dialect.** The SQL is tested on SQLite only. It has not been checked on PostgreSQL or any other engine.
