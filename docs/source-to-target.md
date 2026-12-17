# Source to target

```mermaid
flowchart LR
    subgraph Sources["Source files (CSV, all values read as text)"]
        O["orders.csv<br/>order ID, channel, created at, currency, total"]
        P["processor_events.csv<br/>16-digit event ID, order ref, type, processed at, currency, gross"]
        L["ledger_entries.csv<br/>journal line, order ref, processor ref, posted at (UTC+5), currency, signed amount"]
    end

    subgraph Parse["recon/parse.py + recon/workflow.py"]
        H["Header aliases<br/>conflicts stop the run"]
        N["Key rule, amount to minor units,<br/>timestamp to UTC"]
        S["Refunds negated,<br/>authorizations flagged"]
    end

    subgraph SQL["SQLite (sql/)"]
        T["staged_line"]
        W["side_window<br/>cutoff per reporting zone"]
        A["01 line_audit<br/>duplicates, window, reason"]
        K["02 key_result<br/>aggregate per key, then classify"]
        Hn["03 hints<br/>leading-zero suggestions"]
        C["04 currency_summary<br/>timing / unexplained / not attributed"]
    end

    subgraph Out["Outputs (data/sample/output)"]
        E["exceptions.csv"]
        R["key_results.csv"]
        X["excluded_lines.csv"]
        M["report.md"]
    end

    O --> H
    P --> H
    L --> H
    H --> N --> S --> T
    W --> A
    T --> A --> K --> Hn --> C
    K --> E
    K --> R
    A --> X
    C --> M
    K --> M
```

| Target | Built from | Grain |
|---|---|---|
| `staged_line` | Each CSV row after parsing | One row per input line per check |
| `side_window` | `--period-start`, `--cutoff`, `--lookahead-days`, reporting offsets | One row per check and side |
| `line_audit` | `staged_line` + `side_window` | One row per input line per check |
| `key_result` | `line_audit` | One row per check and business key |
| `currency_summary` | `line_audit` + `key_result` | One row per check and currency |

All tables carry `run_id`, so several runs can live in one database file without mixing.
