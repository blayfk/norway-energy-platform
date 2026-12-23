-- Replacement for check 3 in sql/checks/generation_checks.sql (D-018).
-- B10 (pumped storage) reports only while generating, so absent intervals are not errors.
-- 3a (violation): incomplete days for every production type except B10.
-- Keep the existing check 3 query and add:   AND production_type <> 'B10'
-- 3b (summary, informational): how incomplete B10 is, for reference.
SELECT zone, production_type, COUNT(*) AS rows_present, MIN(interval_start) AS first_interval, MAX(interval_start) AS last_interval
FROM energy.silver.power_generation
WHERE production_type = 'B10'
GROUP BY zone, production_type;
