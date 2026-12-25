-- Forecast versus observation for every stored forecast run (week 6).
-- One row per forecast run, location and valid hour, where a station observation exists for that hour.
-- Errors are forecast minus observation (positive = forecast too high).
-- Caveat: precipitation alignment between MET forecast hours and Frost hourly totals is assumed, not verified.
CREATE OR REPLACE VIEW energy.gold.v_forecast_error AS
SELECT
  f.location_id,
  l.zone,
  f.issued_at,
  f.valid_at,
  f.lead_hours,
  f.temp_c          AS fcst_temp_c,
  o.temp_c          AS obs_temp_c,
  f.temp_c - o.temp_c                 AS temp_error_c,
  f.wind_speed_ms   AS fcst_wind_speed_ms,
  o.wind_speed_ms   AS obs_wind_speed_ms,
  f.wind_speed_ms - o.wind_speed_ms   AS wind_error_ms,
  f.precip_1h_mm    AS fcst_precip_mm,
  o.precip_1h_mm    AS obs_precip_mm,
  f.precip_1h_mm - o.precip_1h_mm     AS precip_error_mm
FROM energy.silver.met_forecast_hourly f
JOIN energy.gold.dim_location l
  ON l.location_id = f.location_id AND l.is_active AND l.station_id IS NOT NULL
JOIN energy.silver.met_observation_hourly o
  ON o.station_id = l.station_id AND o.observed_at = f.valid_at;
