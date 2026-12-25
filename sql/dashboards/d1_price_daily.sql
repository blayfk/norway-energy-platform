-- Daily price level per zone (line chart: x = date_local, y = avg, band = min/max)
SELECT zone, date_local,
       ROUND(AVG(price_eur_mwh_avg), 2) AS avg_price,
       ROUND(MIN(price_eur_mwh_min), 2) AS min_price,
       ROUND(MAX(price_eur_mwh_max), 2) AS max_price
FROM energy.gold.fct_zone_hour
WHERE price_eur_mwh_avg IS NOT NULL
GROUP BY zone, date_local
ORDER BY zone, date_local;
