# Week 6 setup

## 1. Database objects (run in this order)
1. `sql/setup/31_gold_forecast_error_view.sql`
2. `sql/setup/32_gold_model_tables.sql`

If you already ran `32_gold_model_tables.sql` earlier, also run `sql/setup/33_gold_model_metric_scope.sql` (adds the `scope` column and recreates the latest view). On a fresh install skip it.

If a previous run wrote rows without a scope, remove them and re-run the notebook:
`DELETE FROM energy.gold.model_metric WHERE scope IS NULL;`

## 2. First backtest
Run `notebooks/50_model_price_baseline` once. It prints the scores and fills `gold.model_prediction` and `gold.model_metric`.
Check: `SELECT * FROM energy.gold.v_model_metric_latest ORDER BY scope, zone, mae;` (paste it to me and I will help interpret it).

## 3. Weekly job
Create job `model-backtest`: one task running notebook 50 (serverless, Git on `main`), cron `0 30 7 ? * MON`, Europe/Oslo, email on failure, max concurrent runs 1.
It is separate from `daily-pipeline` on purpose: a slow or failing model must never block the data build.

## 4. Dashboard (Databricks AI/BI)
1. Create a dashboard, name it `Norway energy`. Add one dataset per file in `sql/dashboards/` (Data tab, paste the SQL).
2. Add a filter on `zone` shared across datasets.
3. Suggested layout:
   - Row 1: three counters (latest daily average price from d1, latest reservoir fill from d4, latest wind MW from d2) and the pipeline health table (d8).
   - Row 2: `d1` daily price line, `d2` price against wind and hydro (two axes).
   - Row 3: `d3` hourly profile (weekday and weekend lines), `d4` reservoir against price.
   - Row 4: `d5` model leaderboard (bar of MAE by model), `d6` predicted against actual (last 7 days).
   - Row 5: `d7` forecast error by lead time (bars per location, one chart for temperature and one for wind).
4. Publish it and take a screenshot for the README.

## 5. What to look at first
- `d7`: forecast error should grow with lead time. If it does not, the join between forecasts and observations needs a look.
- `d5`: `ridge_cal` and `ridge_wx` should beat `naive_d1`. If not, with so little history that is a finding, not a bug.
