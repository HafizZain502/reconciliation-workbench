-- Step 1: classify every staged line by duplicate status and by reporting window.
-- A row ID that appears with two different contents is a conflict: none of its copies are used.
-- A row ID repeated with identical content keeps its first copy only.
INSERT INTO line_audit
WITH id_stats AS (
    SELECT check_name, side, line_id,
           COUNT(DISTINCT signature) AS n_signatures,
           MIN(seq)                  AS first_seq
    FROM staged_line
    WHERE run_id = :run_id AND fatal_issue IS NULL
    GROUP BY check_name, side, line_id
),
classified AS (
    SELECT s.run_id, s.check_name, s.side, s.seq, s.source_row, s.line_id, s.key, s.currency,
           s.amount_minor, s.ts_utc, s.fatal_issue, s.amount_issue,
           CASE
               WHEN s.fatal_issue IS NOT NULL THEN 'not_checked'
               WHEN i.n_signatures > 1       THEN 'duplicate_conflict'
               WHEN s.seq > i.first_seq      THEN 'duplicate_exact'
               ELSE 'unique'
           END AS dup_class,
           CASE
               WHEN s.fatal_issue IS NOT NULL      THEN 'unplaced'
               WHEN s.ts_utc < w.start_utc         THEN 'before_period'
               WHEN s.ts_utc < w.cutoff_utc        THEN 'in_period'
               WHEN s.ts_utc < w.lookahead_end_utc THEN 'late'
               ELSE 'after_lookahead'
           END AS window_class
    FROM staged_line s
    JOIN side_window w
      ON w.run_id = s.run_id AND w.check_name = s.check_name AND w.side = s.side
    LEFT JOIN id_stats i
      ON i.check_name = s.check_name AND i.side = s.side AND i.line_id = s.line_id
    WHERE s.run_id = :run_id
)
SELECT run_id, check_name, side, seq, source_row, line_id, key, currency, amount_minor, ts_utc,
       dup_class, window_class,
       CASE WHEN dup_class = 'unique'
             AND window_class IN ('in_period', 'late')
             AND amount_minor IS NOT NULL THEN 1 ELSE 0 END AS usable,
       CASE
           WHEN fatal_issue IS NOT NULL              THEN fatal_issue
           WHEN dup_class = 'duplicate_conflict'     THEN 'duplicate_id_conflict'
           WHEN dup_class = 'duplicate_exact'        THEN 'duplicate_id_exact_copy'
           WHEN window_class = 'before_period'       THEN 'before_period'
           WHEN window_class = 'after_lookahead'     THEN 'after_lookahead'
           WHEN amount_issue IS NOT NULL             THEN amount_issue
           ELSE NULL
       END AS reason
FROM classified;
