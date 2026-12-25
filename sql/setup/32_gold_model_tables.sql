-- Model output tables (week 6). Written by notebooks/50_model_price_baseline.
CREATE TABLE IF NOT EXISTS energy.gold.model_prediction (
  zone        STRING    NOT NULL,
  model       STRING    NOT NULL COMMENT 'naive_d1, naive_w1, naive_blend, level_shape, ridge_cal, ridge_wx, ridge_lvl or ridge_lvl_wx',
  hour_utc    TIMESTAMP NOT NULL COMMENT 'Hour being predicted',
  date_local  DATE      NOT NULL COMMENT 'Oslo delivery date',
  y_true      DOUBLE    NOT NULL COMMENT 'Day-ahead price, EUR/MWh',
  y_pred      DOUBLE    NOT NULL COMMENT 'Prediction made at 10:00 Oslo the day before',
  CONSTRAINT pk_model_prediction PRIMARY KEY (zone, model, hour_utc)
) USING DELTA COMMENT 'Rolling-origin backtest predictions; rebuilt in full by each run.';

CREATE TABLE IF NOT EXISTS energy.gold.model_metric (
  run_at              TIMESTAMP NOT NULL,
  data_through        DATE      NOT NULL COMMENT 'Last delivery date included in the backtest',
  scope               STRING    COMMENT 'all_days (models without weather) or forecast_days (all models, days with a stored forecast)',
  zone                STRING    NOT NULL,
  model               STRING    NOT NULL,
  n_hours             BIGINT    NOT NULL COMMENT 'Hours scored (common to all models)',
  mae                 DOUBLE    NOT NULL COMMENT 'Mean absolute error, EUR/MWh',
  rmse                DOUBLE    NOT NULL,
  bias                DOUBLE    NOT NULL COMMENT 'Mean of prediction minus actual',
  mae_vs_baseline_pct DOUBLE    COMMENT 'Change in MAE against naive_d1, negative is better'
) USING DELTA COMMENT 'Backtest scores, one set per run; history is kept.';

CREATE OR REPLACE VIEW energy.gold.v_model_metric_latest AS
SELECT * FROM energy.gold.model_metric
QUALIFY run_at = MAX(run_at) OVER ();
