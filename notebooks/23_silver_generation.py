# Databricks notebook source
# MAGIC %md
# MAGIC # 23 Silver build: power_generation
# MAGIC Parses bronze ENTSO-E files and MERGEs one row per zone, interval and production type
# MAGIC into `silver.power_generation`. ENTSO-E revises realised data, so changed rows are updated.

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
from energy_platform.silver import generation_spark as generation
from energy_platform.silver.generation import load_production_types
from energy_platform.silver.merge import build_merge_sql

catalog = dbutils.widgets.get("catalog")
spark.conf.set("spark.sql.session.timeZone", "UTC")
production_types = load_production_types(os.path.join(repo_root, "config", "production_types.csv"))

parsed = generation.parse_generation_rows(
    spark.table(f"{catalog}.bronze.entsoe_generation_raw"), production_types
)
bad = generation.find_bad_rows(parsed)
if bad.count():
    display(bad.limit(20))
    raise ValueError("bronze generation rows failed validation; see the table above")
generation.latest_per_key(parsed).createOrReplaceTempView("generation_updates")
display(
    spark.sql(
        build_merge_sql(
            f"{catalog}.silver.power_generation",
            "generation_updates",
            generation.KEY,
            generation.VALUES,
        )
    )
)

# COMMAND ----------
display(
    spark.sql(f"""
    SELECT zone, production_group, resolution, count(*) AS rows,
           min(interval_start) AS first_interval, max(interval_start) AS last_interval
    FROM {catalog}.silver.power_generation GROUP BY zone, production_group, resolution
    ORDER BY zone, production_group
    """)
)
