## Environment notes
Databricks Free Edition, tested 2026-12-09. Outbound access from a serverless
notebook reached MET, Frost, ENTSO-E, NVE and GitHub (HTTP 200 or 401 as expected).
silver.power_price loads idempotently (720 rows for NO2, November 2026); clock-change days verified at 23 and 25 hours.