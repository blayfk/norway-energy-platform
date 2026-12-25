-- Weekly reservoir filling against the weekly average price (dual-axis line or scatter)
SELECT zone, reservoir_week_start AS week_start,
       ROUND(MAX(reservoir_fill_pct), 1)   AS reservoir_fill_pct,
       ROUND(AVG(price_eur_mwh_avg), 2)    AS avg_price
FROM energy.gold.fct_zone_hour
WHERE reservoir_week_start IS NOT NULL AND price_eur_mwh_avg IS NOT NULL
GROUP BY zone, reservoir_week_start
ORDER BY zone, week_start;
