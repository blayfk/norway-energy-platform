-- Replace "energy" if you use a different catalog.
CREATE TABLE IF NOT EXISTS energy.gold.dim_location (
  location_id   STRING    NOT NULL COMMENT 'e.g. no2_utsira',
  location_name STRING    NOT NULL,
  location_type STRING    NOT NULL COMMENT 'forecast_point, station or both',
  latitude      DOUBLE    NOT NULL,
  longitude     DOUBLE    NOT NULL,
  elevation_m   INT,
  zone          STRING    NOT NULL COMMENT 'Price zone, NO1 to NO5',
  station_id    STRING    COMMENT 'MET observation station, if any',
  weight        DOUBLE    NOT NULL COMMENT 'Weight when averaging locations to a zone; must be above 0',
  is_active     BOOLEAN   NOT NULL,
  _updated_at   TIMESTAMP NOT NULL,
  CONSTRAINT dim_location_pk PRIMARY KEY (location_id)
)
COMMENT 'Weather locations, loaded from config/locations.csv. Key: location_id.';
-- 7. Locations with a non-positive weight
SELECT * FROM energy.gold.dim_location WHERE weight <= 0;