-- Checks for energy.gold.fct_zone_hour. Violation checks should return NO rows. Summaries always return rows.

-- 1. Duplicate keys (violation)
SELECT zone, hour_utc, COUNT(*) AS n
FROM energy.gold.fct_zone_hour GROUP BY zone, hour_utc HAVING COUNT(*) > 1;

-- 2. Gaps in the hourly spine (violation): rows present vs hours between first and last
SELECT zone, COUNT(*) AS present,
       CAST((unix_timestamp(MAX(hour_utc)) - unix_timestamp(MIN(hour_utc))) / 3600 AS INT) + 1 AS expected
FROM energy.gold.fct_zone_hour GROUP BY zone
HAVING COUNT(*) <> CAST((unix_timestamp(MAX(hour_utc)) - unix_timestamp(MIN(hour_utc))) / 3600 AS INT) + 1;

-- 3. Complete local days must hold exactly hours_in_local_day rows (violation); 23 and 25 are the clock-change days
SELECT zone, date_local, COUNT(*) AS n, MAX(hours_in_local_day) AS expected
FROM energy.gold.fct_zone_hour
GROUP BY zone, date_local
HAVING COUNT(*) <> MAX(hours_in_local_day)
   AND date_local > (SELECT MIN(date_local) FROM energy.gold.fct_zone_hour f2 WHERE f2.zone = fct_zone_hour.zone)
   AND date_local < (SELECT MAX(date_local) FROM energy.gold.fct_zone_hour f2 WHERE f2.zone = fct_zone_hour.zone);

-- 4. Missing prices in the past (violation): day-ahead prices exist for every hour up to today
SELECT zone, date_local, COUNT(*) AS hours_without_price
FROM energy.gold.fct_zone_hour
WHERE price_eur_mwh_avg IS NULL AND date_local <= current_date()
  AND date_local >= (SELECT to_date(from_utc_timestamp(MIN(interval_start), 'Europe/Oslo')) + 1 FROM energy.silver.power_price)
GROUP BY zone, date_local ORDER BY date_local;

-- 5. Forecast look-ahead (violation): fcst_issued_at must be at or before 10:00 Oslo the day before the delivery day
SELECT zone, hour_utc, fcst_issued_at
FROM energy.gold.fct_zone_hour
WHERE fcst_issued_at IS NOT NULL
  AND fcst_issued_at > to_utc_timestamp(CAST(date_sub(date_local, 1) AS TIMESTAMP_NTZ) + INTERVAL 10 HOURS, 'Europe/Oslo');

-- 6. Reservoir look-ahead (violation): the week used must already have been published at that hour
SELECT f.zone, f.hour_utc, f.reservoir_week_start, r.published_at
FROM energy.gold.fct_zone_hour f
JOIN energy.silver.reservoir_weekly r ON r.zone = f.zone AND r.week_start = f.reservoir_week_start
WHERE r.published_at > f.hour_utc;

-- 7. Generation total equals the sum of the groups (violation)
SELECT zone, hour_utc, gen_total_mw,
       gen_hydro_mw + gen_wind_mw + gen_thermal_mw + gen_solar_mw + gen_other_mw AS group_sum
FROM energy.gold.fct_zone_hour
WHERE gen_total_mw IS NOT NULL
  AND ABS(gen_total_mw - (gen_hydro_mw + gen_wind_mw + gen_thermal_mw + gen_solar_mw + gen_other_mw)) > 0.001;

-- 8. Implausible values (violation)
SELECT zone, hour_utc, price_eur_mwh_avg, gen_total_mw, obs_temp_c, obs_wind_speed_ms, reservoir_fill_pct
FROM energy.gold.fct_zone_hour
WHERE price_eur_mwh_avg NOT BETWEEN -500 AND 4000
   OR gen_total_mw < 0
   OR obs_temp_c NOT BETWEEN -50 AND 45
   OR obs_wind_speed_ms NOT BETWEEN 0 AND 80
   OR reservoir_fill_pct NOT BETWEEN 0 AND 110;

-- 9. Coverage per zone (summary): share of hours that have each source
SELECT zone, COUNT(*) AS hours,
       ROUND(100 * AVG(CAST(price_eur_mwh_avg IS NOT NULL AS INT)), 1) AS pct_price,
       ROUND(100 * AVG(CAST(gen_total_mw IS NOT NULL AS INT)), 1) AS pct_generation,
       ROUND(100 * AVG(CAST(obs_temp_c IS NOT NULL AS INT)), 1) AS pct_observed,
       ROUND(100 * AVG(CAST(fcst_temp_c IS NOT NULL AS INT)), 1) AS pct_forecast,
       ROUND(100 * AVG(CAST(reservoir_fill_pct IS NOT NULL AS INT)), 1) AS pct_reservoir
FROM energy.gold.fct_zone_hour GROUP BY zone;

-- 10. Clock-change days (summary): expect 23 hours on 2026-03-29 and 25 on 2026-10-25
SELECT zone, date_local, COUNT(*) AS rows_present, MAX(hours_in_local_day) AS hours_in_local_day
FROM energy.gold.fct_zone_hour
WHERE date_local IN (DATE '2026-03-29', DATE '2026-10-25')
GROUP BY zone, date_local ORDER BY date_local;
