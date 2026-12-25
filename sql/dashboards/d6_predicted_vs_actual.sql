-- Last 7 days: actual price against the best model and the naive baseline (line chart, series = series)
WITH best AS (
  SELECT m.zone, MIN(m.model) AS model
  FROM energy.gold.v_model_metric_latest m
  JOIN (SELECT zone, MIN(mae) AS mae FROM energy.gold.v_model_metric_latest WHERE scope = 'all_days' GROUP BY zone) x
    ON x.zone = m.zone AND x.mae = m.mae
  WHERE m.scope = 'all_days'
  GROUP BY m.zone
), last_day AS (SELECT MAX(date_local) AS d FROM energy.gold.model_prediction)
SELECT p.zone, p.hour_utc, 'actual' AS series, p.y_true AS price
FROM energy.gold.model_prediction p, last_day
WHERE p.model = 'naive_d1' AND p.date_local > date_sub(last_day.d, 7)
UNION ALL
SELECT p.zone, p.hour_utc, p.model AS series, p.y_pred
FROM energy.gold.model_prediction p
JOIN best b ON b.zone = p.zone AND b.model = p.model, last_day
WHERE p.date_local > date_sub(last_day.d, 7)
UNION ALL
SELECT p.zone, p.hour_utc, 'naive_d1' AS series, p.y_pred
FROM energy.gold.model_prediction p, last_day
WHERE p.model = 'naive_d1' AND p.date_local > date_sub(last_day.d, 7)
ORDER BY zone, hour_utc, series;
