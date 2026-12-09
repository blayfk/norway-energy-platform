CREATE CATALOG IF NOT EXISTS energy
  COMMENT 'Norway energy and weather platform';

CREATE SCHEMA IF NOT EXISTS energy.bronze
  COMMENT 'Raw data as ingested. No cleaning.';
CREATE SCHEMA IF NOT EXISTS energy.silver
  COMMENT 'Cleaned, typed, UTC, deduplicated.';
CREATE SCHEMA IF NOT EXISTS energy.gold
  COMMENT 'Dimensional models for dashboards and analysis.';

CREATE VOLUME IF NOT EXISTS energy.bronze.raw
  COMMENT 'Raw API responses, one file per fetch.';
CREATE VOLUME IF NOT EXISTS energy.bronze.checkpoints
  COMMENT 'Auto Loader checkpoints and schema locations.';