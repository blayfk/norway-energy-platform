-- Weather forecast accuracy by lead time (bar charts: mae per variable, one series per location)
SELECT location_id,
       CASE WHEN lead_hours < 6  THEN '0-5 h'
            WHEN lead_hours < 12 THEN '6-11 h'
            WHEN lead_hours < 24 THEN '12-23 h'
            WHEN lead_hours < 48 THEN '24-47 h'
            ELSE '48+ h' END AS lead_bucket,
       COUNT(*)                                  AS n,
       ROUND(AVG(ABS(temp_error_c)), 2)          AS temp_mae_c,
       ROUND(AVG(temp_error_c), 2)               AS temp_bias_c,
       ROUND(AVG(ABS(wind_error_ms)), 2)         AS wind_mae_ms,
       ROUND(AVG(wind_error_ms), 2)              AS wind_bias_ms
FROM energy.gold.v_forecast_error
WHERE temp_error_c IS NOT NULL AND wind_error_ms IS NOT NULL
GROUP BY location_id,
         CASE WHEN lead_hours < 6  THEN '0-5 h'
              WHEN lead_hours < 12 THEN '6-11 h'
              WHEN lead_hours < 24 THEN '12-23 h'
              WHEN lead_hours < 48 THEN '24-47 h'
              ELSE '48+ h' END
ORDER BY location_id, MIN(lead_hours);
