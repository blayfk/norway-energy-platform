-- Average day-ahead price by local hour of day. Replace "energy" if needed.
SELECT hour(from_utc_timestamp(interval_start, 'Europe/Oslo')) AS hour_local,
       round(avg(price_eur_mwh), 2) AS avg_price_eur_mwh
FROM energy.silver.power_price
WHERE zone = 'NO2' AND resolution = 'PT60M'
GROUP BY 1
ORDER BY 1;
