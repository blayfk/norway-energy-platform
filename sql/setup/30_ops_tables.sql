-- Operations schema (week 5): results of the freshness monitor and quality assertions.
CREATE SCHEMA IF NOT EXISTS energy.ops COMMENT 'Pipeline monitoring results';

CREATE TABLE IF NOT EXISTS energy.ops.freshness_result (
  checked_at TIMESTAMP NOT NULL,
  dataset    STRING    NOT NULL,
  zone       STRING,
  latest_utc TIMESTAMP,
  age_hours  DOUBLE,
  status     STRING    NOT NULL COMMENT 'OK, WARN or FAIL',
  detail     STRING
) USING DELTA COMMENT 'One row per dataset (and zone) per freshness run.';

CREATE TABLE IF NOT EXISTS energy.ops.dq_result (
  checked_at  TIMESTAMP NOT NULL,
  assertion   STRING    NOT NULL,
  severity    STRING    NOT NULL COMMENT 'error or warn',
  violations  BIGINT    NOT NULL,
  status      STRING    NOT NULL COMMENT 'OK, WARN or FAIL',
  description STRING
) USING DELTA COMMENT 'One row per assertion per quality run.';

CREATE OR REPLACE VIEW energy.ops.v_freshness_latest AS
SELECT * FROM energy.ops.freshness_result
QUALIFY checked_at = MAX(checked_at) OVER ();

CREATE OR REPLACE VIEW energy.ops.v_dq_latest AS
SELECT * FROM energy.ops.dq_result
QUALIFY checked_at = MAX(checked_at) OVER ();
