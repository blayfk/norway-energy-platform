-- Each query should return zero rows, except the last two, which are for you to read.
-- Replace "energy" if you use a different catalog.

-- 1. Duplicate keys
SELECT zone, interval_start, resolution, production_type, count(*) AS n
FROM energy.silver.power_generation GROUP BY 1, 2, 3, 4 HAVING count(*) > 1;

-- 2. Negative generation or an unknown production group
SELECT * FROM energy.silver.power_generation
WHERE generation_mw < 0 OR production_group NOT IN ('hydro', 'wind', 'thermal', 'solar', 'other');

-- 3. Incomplete days: complete Oslo days should hold 23/24/25 hourly or 92/96/100 quarter-hour
--    intervals per production type (today is excluded because it is still filling up).
--    B10 (pumped storage) is excluded: it reports only while generating, and the gaps are
--    pumping, not missing data (D-018, confirmed).
SELECT zone, production_type, resolution,
       DATE(from_utc_timestamp(interval_start, 'Europe/Oslo')) AS local_date, count(*) AS n
FROM energy.silver.power_generation
WHERE DATE(from_utc_timestamp(interval_start, 'Europe/Oslo')) < current_date()
  AND production_type <> 'B10'
GROUP BY 1, 2, 3, 4
HAVING NOT ((resolution = 'PT60M' AND count(*) IN (23, 24, 25))
         OR (resolution = 'PT15M' AND count(*) IN (92, 96, 100)));

-- 4. Freshness: the latest interval should be within the last 2 days
SELECT zone, max(interval_start) AS latest FROM energy.silver.power_generation
GROUP BY zone HAVING max(interval_start) < current_timestamp() - INTERVAL 2 DAYS;

-- 5. To read: average generation by group over the last 7 days
SELECT production_group, round(avg(generation_mw), 1) AS avg_mw
FROM energy.silver.power_generation
WHERE interval_start > current_timestamp() - INTERVAL 7 DAYS GROUP BY 1 ORDER BY 2 DESC;

-- 6. To read: which production types appear
SELECT production_type, production_type_name, count(*) AS rows
FROM energy.silver.power_generation GROUP BY 1, 2 ORDER BY 3 DESC;
