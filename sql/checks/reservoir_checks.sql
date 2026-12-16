-- Each query should return zero rows, except the last, which is for you to read.
-- Replace "energy" if you use a different catalog.

-- 1. Duplicate keys
SELECT zone, week_start, count(*) AS n
FROM energy.silver.reservoir_weekly GROUP BY zone, week_start HAVING count(*) > 1;

-- 2. Fill level outside 0 to 110, or stored energy not matching fill level times capacity.
--    Values a little above 100 are real: reservoirs can hold more than their nominal capacity.
SELECT * FROM energy.silver.reservoir_weekly
WHERE fill_pct NOT BETWEEN 0 AND 110
   OR abs(energy_twh - fill_pct / 100 * capacity_twh) > 0.05;

-- 3. Gaps: weeks missing between a zone's first and last week
SELECT zone, count(*) AS weeks, datediff(max(week_start), min(week_start)) / 7 + 1 AS expected_weeks
FROM energy.silver.reservoir_weekly GROUP BY zone
HAVING count(*) <> datediff(max(week_start), min(week_start)) / 7 + 1;

-- 4. Zones in reservoir data that are not in dim_zone
SELECT DISTINCT r.zone FROM energy.silver.reservoir_weekly r
LEFT JOIN energy.gold.dim_zone z ON r.zone = z.zone WHERE z.zone IS NULL;

-- 5. Stale data: the latest week should end within the last 14 days
SELECT zone, max(week_end) AS latest_week FROM energy.silver.reservoir_weekly
GROUP BY zone HAVING max(week_end) < current_date() - INTERVAL 14 DAYS;

-- 6. To read: the latest value per zone
SELECT zone, week_end, round(fill_pct, 1) AS fill_pct, capacity_twh, published_at
FROM energy.silver.reservoir_weekly
QUALIFY row_number() OVER (PARTITION BY zone ORDER BY week_end DESC) = 1
ORDER BY zone;
