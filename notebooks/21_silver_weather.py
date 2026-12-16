# Databricks notebook source
# /// script
# [tool.databricks.environment]
# environment_version = "6"
# ///
# MAGIC %md
# MAGIC # 21 Silver build: weather
# MAGIC Parses bronze forecasts and observations and MERGEs them into silver.
# MAGIC Forecast rows are insert-only (a forecast run never changes). Observation rows are
# MAGIC updated when Frost revises a value. Running it twice changes nothing.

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

from energy_platform.silver import met_forecast_spark as forecast
from energy_platform.silver import met_observation_spark as observation
from energy_platform.silver.merge import build_merge_sql

catalog = dbutils.widgets.get("catalog")
spark.conf.set("spark.sql.session.timeZone", "UTC")

# COMMAND ----------

# Forecasts
parsed = forecast.parse_forecast_rows(spark.table(f"{catalog}.bronze.met_forecast_raw"))
bad = forecast.find_bad_rows(parsed)
if bad.count():
    display(bad.limit(20))
    raise ValueError("bronze forecast rows failed validation; see the table above")
forecast.latest_per_key(parsed).createOrReplaceTempView("forecast_updates")
display(
    spark.sql(
        build_merge_sql(
            f"{catalog}.silver.met_forecast_hourly",
            "forecast_updates",
            forecast.KEY,
            forecast.VALUES,
            insert_only=True,
        )
    )
)

# COMMAND ----------

# Observations
readings = observation.parse_observation_readings(
    spark.table(f"{catalog}.bronze.frost_observation_raw")
)
bad = observation.find_bad_readings(readings)
if bad.count():
    display(bad.limit(20))
    raise ValueError("bronze observation readings failed validation; see the table above")
observation.pivot_observations(readings).createOrReplaceTempView("observation_updates")
display(
    spark.sql(
        build_merge_sql(
            f"{catalog}.silver.met_observation_hourly",
            "observation_updates",
            observation.KEY,
            observation.VALUES,
        )
    )
)

# COMMAND ----------

display(
    spark.sql(f"""
    SELECT 'forecast' AS table_name, count(*) AS rows, min(issued_at) AS first_issued,
           max(issued_at) AS last_issued FROM {catalog}.silver.met_forecast_hourly
    UNION ALL
    SELECT 'observation', count(*), min(observed_at), max(observed_at)
    FROM {catalog}.silver.met_observation_hourly
    """)
)
