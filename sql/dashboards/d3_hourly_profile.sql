-- Average price by local hour of day, weekdays against weekends (line chart)
SELECT zone,
       hour(hour_local) AS local_hour,
       CASE WHEN dayofweek(date_local) IN (1, 7) THEN 'Weekend' ELSE 'Weekday' END AS day_type,
       ROUND(AVG(price_eur_mwh_avg), 2) AS avg_price
FROM energy.gold.fct_zone_hour
WHERE price_eur_mwh_avg IS NOT NULL
GROUP BY zone, hour(hour_local), CASE WHEN dayofweek(date_local) IN (1, 7) THEN 'Weekend' ELSE 'Weekday' END
ORDER BY zone, day_type, local_hour;
