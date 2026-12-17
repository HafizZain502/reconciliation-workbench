-- Step 3: suggestions that are reported but never applied.
-- An unmatched key that would pair with an unmatched key on the other side if leading
-- zeros were ignored gets a hint. The keys stay unmatched: '007' and '7' may be different orders.
UPDATE key_result
SET hint = 'possible match if leading zeros were ignored: ' || (
    SELECT group_concat(o.key, ',')
    FROM key_result o
    WHERE o.run_id = key_result.run_id
      AND o.check_name = key_result.check_name
      AND o.status = CASE key_result.status WHEN 'missing_in_left' THEN 'missing_in_right' ELSE 'missing_in_left' END
      AND o.key <> key_result.key
      AND ltrim(o.key, '0') = ltrim(key_result.key, '0')
)
WHERE run_id = :run_id
  AND status IN ('missing_in_left', 'missing_in_right')
  AND EXISTS (
    SELECT 1 FROM key_result o
    WHERE o.run_id = key_result.run_id
      AND o.check_name = key_result.check_name
      AND o.status = CASE key_result.status WHEN 'missing_in_left' THEN 'missing_in_right' ELSE 'missing_in_left' END
      AND o.key <> key_result.key
      AND ltrim(o.key, '0') = ltrim(key_result.key, '0')
);
