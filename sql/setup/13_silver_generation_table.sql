-- Replace "energy" if you use a different catalog.
CREATE TABLE IF NOT EXISTS energy.silver.power_generation (
  zone                 STRING    NOT NULL COMMENT 'Price zone, NO1 to NO5',
  interval_start       TIMESTAMP NOT NULL COMMENT 'Start of the interval, UTC',
  interval_end         TIMESTAMP NOT NULL COMMENT 'End of the interval, UTC',
  resolution           STRING    NOT NULL COMMENT 'ISO 8601 duration: PT60M or PT15M',
  production_type      STRING    NOT NULL COMMENT 'ENTSO-E code, e.g. B12 hydro water reservoir',
  production_type_name STRING    NOT NULL COMMENT 'Readable name',
  production_group     STRING    NOT NULL COMMENT 'hydro, wind, thermal, solar or other (config/production_types.csv)',
  generation_mw        DOUBLE    NOT NULL COMMENT 'Average actual generation over the interval, MW',
  _ingested_at         TIMESTAMP NOT NULL COMMENT 'First load into silver, UTC',
  _updated_at          TIMESTAMP NOT NULL COMMENT 'Last upsert, UTC',
  CONSTRAINT power_generation_pk PRIMARY KEY (zone, interval_start, resolution, production_type)
)
COMMENT 'ENTSO-E actual generation per production type. Consumption (pumping) is not stored.';
