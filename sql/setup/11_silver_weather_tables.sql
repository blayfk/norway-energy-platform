-- Replace "energy" if you use a different catalog.
CREATE TABLE IF NOT EXISTS energy.silver.met_forecast_hourly (
  location_id     STRING    NOT NULL COMMENT 'FK to gold.dim_location',
  issued_at       TIMESTAMP NOT NULL COMMENT 'Forecast run time from the response (UTC), not the fetch time',
  valid_at        TIMESTAMP NOT NULL COMMENT 'The forecast time step (UTC)',
  lead_hours      INT       NOT NULL COMMENT 'Whole hours from the hour of issue to valid_at',
  temp_c          DOUBLE    COMMENT 'air_temperature',
  wind_speed_ms   DOUBLE    COMMENT 'wind_speed',
  wind_from_deg   DOUBLE    COMMENT 'wind_from_direction',
  cloud_cover_pct DOUBLE    COMMENT 'cloud_area_fraction',
  humidity_pct    DOUBLE    COMMENT 'relative_humidity',
  pressure_hpa    DOUBLE    COMMENT 'air_pressure_at_sea_level',
  precip_1h_mm    DOUBLE    COMMENT 'From next_1_hours; null for the later 6-hourly steps',
  symbol_code     STRING    COMMENT 'Weather symbol from next_1_hours, if present',
  _ingested_at    TIMESTAMP NOT NULL COMMENT 'First load into silver, UTC',
  _updated_at     TIMESTAMP NOT NULL COMMENT 'Last upsert, UTC',
  CONSTRAINT met_forecast_hourly_pk PRIMARY KEY (location_id, issued_at, valid_at)
)
COMMENT 'MET locationforecast steps. Every forecast run is kept. Key: location_id, issued_at, valid_at.';

CREATE TABLE IF NOT EXISTS energy.silver.met_observation_hourly (
  station_id     STRING    NOT NULL COMMENT 'MET station, e.g. SN47300',
  observed_at    TIMESTAMP NOT NULL COMMENT 'Observation time (UTC)',
  temp_c         DOUBLE    COMMENT 'air_temperature',
  wind_speed_ms  DOUBLE    COMMENT 'wind_speed',
  wind_from_deg  DOUBLE    COMMENT 'wind_from_direction',
  humidity_pct   DOUBLE    COMMENT 'relative_humidity',
  pressure_hpa   DOUBLE    COMMENT 'air_pressure_at_sea_level',
  precip_1h_mm   DOUBLE    COMMENT 'sum(precipitation_amount PT1H)',
  snow_depth_cm  DOUBLE    COMMENT 'surface_snow_thickness; Frost code -1 (no snow) stored as 0; null where not reported',
  quality_code   INT       COMMENT 'Worst Frost quality code among the elements in the row',
  _ingested_at   TIMESTAMP NOT NULL COMMENT 'First load into silver, UTC',
  _updated_at    TIMESTAMP NOT NULL COMMENT 'Last upsert, UTC',
  CONSTRAINT met_observation_hourly_pk PRIMARY KEY (station_id, observed_at)
)
COMMENT 'Hourly Frost observations per station. Key: station_id, observed_at.';
