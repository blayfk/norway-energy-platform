-- Daily price against wind and hydro generation (use days with complete generation only)
SELECT zone, date_local,
       ROUND(AVG(price_eur_mwh_avg), 2) AS avg_price,
       ROUND(AVG(gen_wind_mw), 0)       AS avg_wind_mw,
       ROUND(AVG(gen_hydro_mw), 0)      AS avg_hydro_mw
FROM energy.gold.fct_zone_hour
WHERE price_eur_mwh_avg IS NOT NULL AND gen_total_mw IS NOT NULL
GROUP BY zone, date_local
HAVING COUNT(*) = MAX(hours_in_local_day)
ORDER BY zone, date_local;
