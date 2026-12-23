-- gold.fct_zone_hour: one row per zone per UTC hour (week 4).
-- No CHECK constraints: Databricks Free Edition accepts only PRIMARY KEY / FOREIGN KEY.
CREATE TABLE IF NOT EXISTS energy.gold.fct_zone_hour (
  zone                 STRING        NOT NULL COMMENT 'NO1 to NO5',
  hour_utc             TIMESTAMP     NOT NULL COMMENT 'Start of the UTC hour',
  hour_local           TIMESTAMP_NTZ NOT NULL COMMENT 'Europe/Oslo wall clock, presentation only',
  date_local           DATE          NOT NULL,
  hours_in_local_day   INT           NOT NULL COMMENT '23, 24 or 25',
  price_eur_mwh_avg    DOUBLE,
  price_eur_mwh_min    DOUBLE,
  price_eur_mwh_max    DOUBLE,
  price_interval_count INT,
  gen_hydro_mw         DOUBLE COMMENT 'Hourly mean MW; null when a reported type is incomplete; absent B10 counts as 0 (D-018)',
  gen_wind_mw          DOUBLE,
  gen_thermal_mw       DOUBLE,
  gen_solar_mw         DOUBLE,
  gen_other_mw         DOUBLE,
  gen_total_mw         DOUBLE,
  obs_temp_c           DOUBLE,
  obs_wind_speed_ms    DOUBLE,
  obs_precip_mm        DOUBLE,
  obs_snow_depth_cm    DOUBLE,
  fcst_temp_c          DOUBLE,
  fcst_wind_speed_ms   DOUBLE,
  fcst_precip_mm       DOUBLE,
  fcst_issued_at       TIMESTAMP,
  reservoir_fill_pct   DOUBLE,
  reservoir_week_start DATE,
  _built_at            TIMESTAMP     NOT NULL,
  CONSTRAINT pk_fct_zone_hour PRIMARY KEY (zone, hour_utc)
) USING DELTA
COMMENT 'One row per zone per UTC hour: price, generation, weather, reservoir.';
