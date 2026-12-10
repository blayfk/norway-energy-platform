-- Each query should return zero rows. Replace "energy" if you use a different catalog.

-- 1. Duplicate keys
SELECT zone, interval_start, resolution, count(*) AS n
FROM energy.silver.power_price
GROUP BY zone, interval_start, resolution
HAVING count(*) > 1;

-- 2. Hourly days with an impossible number of intervals (expect 23, 24 or 25 per Oslo day)
SELECT zone,
       DATE(from_utc_timestamp(interval_start, 'Europe/Oslo')) AS local_date,
       count(*) AS n
FROM energy.silver.power_price
WHERE resolution = 'PT60M'
GROUP BY zone, DATE(from_utc_timestamp(interval_start, 'Europe/Oslo'))
HAVING count(*) NOT IN (23, 24, 25);

-- 3. Intervals whose length does not match the resolution
SELECT *
FROM energy.silver.power_price
WHERE (resolution = 'PT60M' AND unix_timestamp(interval_end) - unix_timestamp(interval_start) <> 3600)
   OR (resolution = 'PT15M' AND unix_timestamp(interval_end) - unix_timestamp(interval_start) <> 900);
