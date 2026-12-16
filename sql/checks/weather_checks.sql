-- Each query should return zero rows, except the last two, which are for you to read.
-- Replace "energy" if you use a different catalog.

-- 1. Duplicate keys
SELECT location_id, issued_at, valid_at, count(*) AS n
FROM energy.silver.met_forecast_hourly GROUP BY 1, 2, 3 HAVING count(*) > 1;

SELECT station_id, observed_at, count(*) AS n
FROM energy.silver.met_observation_hourly GROUP BY 1, 2 HAVING count(*) > 1;

-- 2. Forecast steps before the hour of issue, or locations missing from dim_location
SELECT * FROM energy.silver.met_forecast_hourly WHERE lead_hours < 0;

SELECT DISTINCT f.location_id
FROM energy.silver.met_forecast_hourly f
LEFT JOIN energy.gold.dim_location d ON f.location_id = d.location_id
WHERE d.location_id IS NULL;

-- 3. Observation stations that are not in dim_location
SELECT DISTINCT o.station_id
FROM energy.silver.met_observation_hourly o
LEFT JOIN energy.gold.dim_location d ON o.station_id = d.station_id
WHERE d.station_id IS NULL;

-- 4. Implausible values
SELECT * FROM energy.silver.met_observation_hourly
WHERE temp_c NOT BETWEEN -50 AND 45 OR wind_speed_ms < 0 OR humidity_pct NOT BETWEEN 0 AND 100
   OR pressure_hpa NOT BETWEEN 900 AND 1100 OR precip_1h_mm < 0 OR snow_depth_cm < 0;

SELECT * FROM energy.silver.met_forecast_hourly
WHERE temp_c NOT BETWEEN -50 AND 45 OR wind_speed_ms < 0 OR humidity_pct NOT BETWEEN 0 AND 100
   OR pressure_hpa NOT BETWEEN 900 AND 1100 OR precip_1h_mm < 0;

-- 5. To read: how many forecast runs per location in the last 24 hours (expect several)
SELECT location_id, count(DISTINCT issued_at) AS runs_last_24h, max(issued_at) AS latest_run
FROM energy.silver.met_forecast_hourly
WHERE issued_at > current_timestamp() - INTERVAL 24 HOURS
GROUP BY location_id;

-- 6. To read: observation hours per station for the last 3 days (expect close to 72)
SELECT station_id, count(*) AS hours, max(observed_at) AS latest_hour
FROM energy.silver.met_observation_hourly
WHERE observed_at > current_timestamp() - INTERVAL 3 DAYS
GROUP BY station_id;
