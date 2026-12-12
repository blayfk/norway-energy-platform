-- Replace "energy" if you use a different catalog.
CREATE TABLE IF NOT EXISTS energy.silver.power_price (
  zone           STRING    NOT NULL COMMENT 'Price zone, NO1 to NO5',
  interval_start TIMESTAMP NOT NULL COMMENT 'Start of the delivery interval, UTC',
  interval_end   TIMESTAMP NOT NULL COMMENT 'End of the delivery interval, UTC',
  resolution     STRING    NOT NULL COMMENT 'ISO 8601 duration: PT60M or PT15M',
  price_eur_mwh  DOUBLE    NOT NULL COMMENT 'Day-ahead price in EUR per MWh',
  _ingested_at   TIMESTAMP NOT NULL COMMENT 'First load into silver, UTC',
  _updated_at    TIMESTAMP NOT NULL COMMENT 'Last upsert, UTC',
  CONSTRAINT power_price_pk PRIMARY KEY (zone, interval_start, resolution)
  --CONSTRAINT valid_resolution CHECK (resolution IN ('PT60M', 'PT15M'))
)
COMMENT 'Day-ahead prices per zone and delivery interval. Key: zone, interval_start, resolution.';
