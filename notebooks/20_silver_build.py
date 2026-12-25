# Databricks notebook source
# /// script
# [tool.databricks.environment]
# environment_version = "6"
# ///
# MAGIC %md
# MAGIC # 20 Silver build: power_price
# MAGIC Parses bronze price rows, keeps the latest ingestion per interval, and MERGEs into
# MAGIC `silver.power_price`. Running it twice changes nothing.

# COMMAND ----------

import os
import sys

repo_root = os.path.abspath(os.path.join(os.getcwd(), ".."))
for path in (repo_root, os.path.join(repo_root, "src")):
    if path not in sys.path:
        sys.path.insert(0, path)

# COMMAND ----------

dbutils.widgets.text("catalog", "energy")

# COMMAND ----------

from energy_platform.silver.power_price_spark import find_bad_rows, latest_per_key, parse_price_rows

catalog = dbutils.widgets.get("catalog")
spark.conf.set("spark.sql.session.timeZone", "UTC")

bronze = spark.table(f"{catalog}.bronze.hvakosterstrommen_price_raw")
parsed = parse_price_rows(bronze)

bad = find_bad_rows(parsed)
bad_count = bad.count()
if bad_count:
    display(bad.limit(20))
    raise ValueError(f"{bad_count} bronze rows failed validation; see the table above")

latest_per_key(parsed).createOrReplaceTempView("price_updates")

# COMMAND ----------

result = spark.sql(f"""
MERGE INTO {catalog}.silver.power_price AS t
USING price_updates AS s
  ON t.zone = s.zone
 AND t.interval_start = s.interval_start
 AND t.resolution = s.resolution
WHEN MATCHED AND NOT (t.price_eur_mwh <=> s.price_eur_mwh AND t.interval_end <=> s.interval_end)
  THEN UPDATE SET
    price_eur_mwh = s.price_eur_mwh,
    interval_end = s.interval_end,
    _updated_at = current_timestamp()
WHEN NOT MATCHED THEN INSERT
  (zone, interval_start, interval_end, resolution, price_eur_mwh, _ingested_at, _updated_at)
  VALUES
  (s.zone, s.interval_start, s.interval_end, s.resolution, s.price_eur_mwh,
   current_timestamp(), current_timestamp())
""")
display(result)

# COMMAND ----------

display(
    spark.sql(f"""
SELECT zone, resolution, count(*) AS rows,
       min(interval_start) AS first_interval, max(interval_start) AS last_interval
FROM {catalog}.silver.power_price
GROUP BY zone, resolution
""")
)
