# Databricks notebook source
# MAGIC %md
# MAGIC # 22 Silver build: reservoir_weekly
# MAGIC Parses bronze reservoir files and MERGEs one row per zone and week into
# MAGIC `silver.reservoir_weekly`. NVE can revise a value, so changed rows are updated.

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
from energy_platform.silver import reservoir_spark as reservoir
from energy_platform.silver.merge import build_merge_sql

catalog = dbutils.widgets.get("catalog")
spark.conf.set("spark.sql.session.timeZone", "UTC")

parsed = reservoir.parse_reservoir_rows(spark.table(f"{catalog}.bronze.nve_reservoir_raw"))
bad = reservoir.find_bad_rows(parsed)
if bad.count():
    display(bad.limit(20))
    raise ValueError("bronze reservoir rows failed validation; see the table above")
reservoir.latest_per_key(parsed).createOrReplaceTempView("reservoir_updates")
display(
    spark.sql(
        build_merge_sql(
            f"{catalog}.silver.reservoir_weekly",
            "reservoir_updates",
            reservoir.KEY,
            reservoir.VALUES,
        )
    )
)

# COMMAND ----------
display(
    spark.sql(f"""
    SELECT zone, count(*) AS weeks, min(week_start) AS first_week, max(week_end) AS latest_week
    FROM {catalog}.silver.reservoir_weekly GROUP BY zone ORDER BY zone
    """)
)
