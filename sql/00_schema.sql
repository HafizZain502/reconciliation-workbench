-- Schema for the reconciliation workbench. Dialect: SQLite 3 (tested on 3.45 and 3.53).
-- Every result row carries run_id, so a rerun with identical inputs replaces its own rows.

CREATE TABLE IF NOT EXISTS run (
    run_id       TEXT NOT NULL,
    check_name   TEXT NOT NULL,
    left_label   TEXT NOT NULL,
    right_label  TEXT NOT NULL,
    params_json  TEXT NOT NULL,
    PRIMARY KEY (run_id, check_name)
);

-- One row per input line after Python parsing. Identifiers and amounts stay as text
-- next to their parsed form; amount_minor is an integer in the currency's minor unit.
CREATE TABLE IF NOT EXISTS staged_line (
    run_id        TEXT NOT NULL,
    check_name    TEXT NOT NULL,
    side          TEXT NOT NULL CHECK (side IN ('left', 'right')),
    seq           INTEGER NOT NULL,          -- 1-based position in the input list for this check
    source_row    INTEGER,                   -- line number in the source CSV (header = 1), if known
    line_id       TEXT NOT NULL,             -- source row ID, kept exactly as written (trimmed)
    raw_key       TEXT NOT NULL,
    key           TEXT NOT NULL,             -- business key after the key rule
    currency      TEXT NOT NULL,
    amount_raw    TEXT NOT NULL,
    amount_minor  INTEGER,                   -- NULL means unknown or unusable, never zero
    ts_raw        TEXT NOT NULL,
    ts_utc        TEXT,                      -- canonical 'YYYY-MM-DDTHH:MM:SSZ'
    fatal_issue   TEXT,                      -- line cannot be placed or keyed
    amount_issue  TEXT,                      -- line is placed but its amount is unknown
    signature     TEXT NOT NULL,             -- key|currency|amount|ts, used for duplicate checks
    PRIMARY KEY (run_id, check_name, side, seq)
);

-- Period boundaries per side, already converted from local wall time to UTC.
CREATE TABLE IF NOT EXISTS side_window (
    run_id             TEXT NOT NULL,
    check_name         TEXT NOT NULL,
    side               TEXT NOT NULL,
    start_utc          TEXT NOT NULL,
    cutoff_utc         TEXT NOT NULL,
    lookahead_end_utc  TEXT NOT NULL,
    PRIMARY KEY (run_id, check_name, side)
);

CREATE TABLE IF NOT EXISTS line_audit (
    run_id        TEXT NOT NULL,
    check_name    TEXT NOT NULL,
    side          TEXT NOT NULL,
    seq           INTEGER NOT NULL,
    source_row    INTEGER,
    line_id       TEXT NOT NULL,
    key           TEXT NOT NULL,
    currency      TEXT NOT NULL,
    amount_minor  INTEGER,
    ts_utc        TEXT,
    dup_class     TEXT NOT NULL,   -- unique | duplicate_exact | duplicate_conflict | not_checked
    window_class  TEXT NOT NULL,   -- in_period | late | before_period | after_lookahead | unplaced
    usable        INTEGER NOT NULL,
    reason        TEXT,            -- why the line is not used as-is; NULL for normal lines
    PRIMARY KEY (run_id, check_name, side, seq)
);

CREATE TABLE IF NOT EXISTS key_result (
    run_id            TEXT NOT NULL,
    check_name        TEXT NOT NULL,
    key               TEXT NOT NULL,
    currencies        TEXT NOT NULL,
    status            TEXT NOT NULL,
    left_lines        INTEGER NOT NULL,
    right_lines       INTEGER NOT NULL,
    left_in_period    INTEGER,
    right_in_period   INTEGER,
    left_late         INTEGER,
    right_late        INTEGER,
    gap               INTEGER,
    timing_explained  INTEGER,
    unexplained       INTEGER,
    hint              TEXT,
    PRIMARY KEY (run_id, check_name, key)
);

CREATE TABLE IF NOT EXISTS currency_summary (
    run_id             TEXT NOT NULL,
    check_name         TEXT NOT NULL,
    currency           TEXT NOT NULL,
    left_total         INTEGER NOT NULL,
    right_total        INTEGER NOT NULL,
    net_gap            INTEGER NOT NULL,
    timing_explained   INTEGER NOT NULL,
    unexplained        INTEGER NOT NULL,
    not_attributed     INTEGER NOT NULL,
    PRIMARY KEY (run_id, check_name, currency)
);
