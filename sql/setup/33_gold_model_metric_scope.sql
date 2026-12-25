-- Migration for installs that ran 32_gold_model_tables.sql before the scope column existed (week 6, version 2).
-- Safe to skip on a fresh install: 32_gold_model_tables.sql already has the column.
ALTER TABLE energy.gold.model_metric ADD COLUMN scope STRING COMMENT 'all_days or forecast_days';
UPDATE energy.gold.model_metric SET scope = 'forecast_days' WHERE scope IS NULL;

-- A view created with SELECT * keeps the old column list, so recreate it.
CREATE OR REPLACE VIEW energy.gold.v_model_metric_latest AS
SELECT * FROM energy.gold.model_metric
QUALIFY run_at = MAX(run_at) OVER ();
