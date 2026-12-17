-- Step 2: aggregate one-to-many lines to one row per business key and side, THEN compare.
-- The key universe is every key with at least one in-period line on either side.
-- Status precedence (first rule that applies wins):
--   ambiguous_duplicate > unknown_amount > currency_mismatch > missing_in_left >
--   missing_in_right > matched > timing > amount_mismatch
INSERT INTO key_result
WITH considered AS (
    SELECT *
    FROM line_audit
    WHERE run_id = :run_id
      AND window_class IN ('in_period', 'late')
      AND dup_class IN ('unique', 'duplicate_conflict')
),
universe AS (
    SELECT DISTINCT check_name, key FROM considered WHERE window_class = 'in_period'
),
agg AS (
    SELECT u.check_name, u.key,
           SUM(c.side = 'left')  AS left_lines,
           SUM(c.side = 'right') AS right_lines,
           COALESCE(SUM(CASE WHEN c.side = 'left'  AND c.window_class = 'in_period' AND c.dup_class = 'unique' THEN c.amount_minor END), 0) AS left_in,
           COALESCE(SUM(CASE WHEN c.side = 'right' AND c.window_class = 'in_period' AND c.dup_class = 'unique' THEN c.amount_minor END), 0) AS right_in,
           COALESCE(SUM(CASE WHEN c.side = 'left'  AND c.window_class = 'late'      AND c.dup_class = 'unique' THEN c.amount_minor END), 0) AS left_late,
           COALESCE(SUM(CASE WHEN c.side = 'right' AND c.window_class = 'late'      AND c.dup_class = 'unique' THEN c.amount_minor END), 0) AS right_late,
           MAX(c.dup_class = 'duplicate_conflict')                     AS has_conflict,
           MAX(c.dup_class = 'unique' AND c.amount_minor IS NULL)      AS has_unknown,
           COUNT(DISTINCT c.currency)                                  AS n_currencies
    FROM universe u
    JOIN considered c ON c.check_name = u.check_name AND c.key = u.key
    GROUP BY u.check_name, u.key
),
status AS (
    SELECT agg.*,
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
    FROM agg
)
SELECT :run_id, check_name, key,
       (SELECT group_concat(currency, ',') FROM (
            SELECT DISTINCT c2.currency FROM considered c2
            WHERE c2.check_name = status.check_name AND c2.key = status.key
            ORDER BY c2.currency)) AS currencies,
       status, left_lines, right_lines,
       CASE WHEN status IN ('ambiguous_duplicate', 'unknown_amount', 'currency_mismatch') THEN NULL ELSE left_in    END,
       CASE WHEN status IN ('ambiguous_duplicate', 'unknown_amount', 'currency_mismatch') THEN NULL ELSE right_in   END,
       CASE WHEN status IN ('ambiguous_duplicate', 'unknown_amount', 'currency_mismatch') THEN NULL ELSE left_late  END,
       CASE WHEN status IN ('ambiguous_duplicate', 'unknown_amount', 'currency_mismatch') THEN NULL ELSE right_late END,
       CASE WHEN status IN ('ambiguous_duplicate', 'unknown_amount', 'currency_mismatch') THEN NULL ELSE left_in - right_in END AS gap,
       CASE
           WHEN status IN ('ambiguous_duplicate', 'unknown_amount', 'currency_mismatch') THEN NULL
           WHEN status = 'timing'          THEN left_in - right_in
           WHEN status = 'amount_mismatch' THEN (left_in - right_in) - ((left_in + left_late) - (right_in + right_late))
           ELSE 0
       END AS timing_explained,
       CASE
           WHEN status IN ('ambiguous_duplicate', 'unknown_amount', 'currency_mismatch') THEN NULL
           WHEN status IN ('missing_in_left', 'missing_in_right') THEN left_in - right_in
           WHEN status = 'amount_mismatch' THEN (left_in + left_late) - (right_in + right_late)
           ELSE 0
       END AS unexplained,
       NULL AS hint
FROM status;
