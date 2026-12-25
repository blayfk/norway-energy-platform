-- Latest backtest scores. Add a dashboard filter on scope (all_days is the main comparison).
SELECT scope, zone, model, n_hours, ROUND(mae, 2) AS mae, ROUND(rmse, 2) AS rmse,
       ROUND(bias, 2) AS bias, ROUND(mae_vs_baseline_pct, 1) AS mae_vs_naive_d1_pct, data_through
FROM energy.gold.v_model_metric_latest
ORDER BY scope, zone, mae;
