-- Replace "energy" if you use a different catalog.
-- If you created an earlier version of this table, drop it first: DROP TABLE energy.silver.reservoir_weekly;
CREATE TABLE IF NOT EXISTS energy.silver.reservoir_weekly (
  zone               STRING    NOT NULL COMMENT 'Price zone, NO1 to NO5 (NVE electricity area number n is NOn)',
  week_start         DATE      NOT NULL COMMENT 'Monday of the ISO week',
  week_end           DATE      NOT NULL COMMENT 'Sunday of the ISO week; this is the date NVE reports (dato_Id)',
  iso_year           INT       NOT NULL,
  iso_week           INT       NOT NULL,
  fill_pct           DOUBLE    NOT NULL COMMENT 'Reservoir filling in percent. Normally 0 to 100, can reach about 102 when a reservoir exceeds nominal capacity (NVE reports a fraction)',
  capacity_twh       DOUBLE    COMMENT 'Reservoir capacity in TWh',
  energy_twh         DOUBLE    COMMENT 'Stored energy in TWh',
  fill_pct_prev_week DOUBLE    COMMENT 'Filling in percent one week earlier',
  published_at       TIMESTAMP NOT NULL COMMENT 'When the value became public: Wednesday 13:00 Oslo time after week_end, UTC. Use it for as-of joins',
  _ingested_at       TIMESTAMP NOT NULL COMMENT 'First load into silver, UTC',
  _updated_at        TIMESTAMP NOT NULL COMMENT 'Last upsert, UTC',
  CONSTRAINT reservoir_weekly_pk PRIMARY KEY (zone, week_start)
)
COMMENT 'Weekly reservoir filling per price zone from NVE. Key: zone, week_start.';
