-- Step 4: totals per check and currency. Amounts in different currencies are never added.
-- not_attributed = net_gap - timing_explained - unexplained: money sitting in keys whose
-- status prevents attribution (ambiguous duplicates, unknown amounts, currency mismatches).
INSERT INTO currency_summary
WITH totals AS (
    SELECT check_name, currency,
           COALESCE(SUM(CASE WHEN side = 'left'  THEN amount_minor END), 0) AS left_total,
           COALESCE(SUM(CASE WHEN side = 'right' THEN amount_minor END), 0) AS right_total
    FROM line_audit
    WHERE run_id = :run_id AND usable = 1 AND window_class = 'in_period'
    GROUP BY check_name, currency
),
attributed AS (
    SELECT check_name, currencies AS currency,
           SUM(timing_explained) AS timing_explained,
           SUM(unexplained)      AS unexplained
    FROM key_result
    WHERE run_id = :run_id AND timing_explained IS NOT NULL
    GROUP BY check_name, currencies
)
SELECT :run_id, t.check_name, t.currency, t.left_total, t.right_total,
       t.left_total - t.right_total,
       COALESCE(a.timing_explained, 0),
       COALESCE(a.unexplained, 0),
       (t.left_total - t.right_total) - COALESCE(a.timing_explained, 0) - COALESCE(a.unexplained, 0)
FROM totals t
LEFT JOIN attributed a ON a.check_name = t.check_name AND a.currency = t.currency;
