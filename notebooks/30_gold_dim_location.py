# Databricks notebook source
# /// script
# [tool.databricks.environment]
# environment_version = "6"
# ///
# MAGIC %md
# MAGIC # 30 Gold: dim_location
# MAGIC Loads config/locations.csv into gold.dim_location. Locations removed from the CSV are
# MAGIC deactivated, not deleted. Running it twice changes nothing.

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

from pyspark.sql import types as T

from energy_platform.gold.dim_location import build_dim_location_merge, read_locations

catalog = dbutils.widgets.get("catalog")
rows = read_locations(os.path.join(repo_root, "config", "locations.csv"))
schema = T.StructType(
    [
        T.StructField("location_id", T.StringType(), False),
        T.StructField("location_name", T.StringType(), False),
        T.StructField("location_type", T.StringType(), False),
        T.StructField("latitude", T.DoubleType(), False),
        T.StructField("longitude", T.DoubleType(), False),
        T.StructField("elevation_m", T.IntegerType(), True),
        T.StructField("zone", T.StringType(), False),
        T.StructField("station_id", T.StringType(), True),
        T.StructField("weight", T.DoubleType(), False),
        T.StructField("is_active", T.BooleanType(), False),
    ]
)
spark.createDataFrame(
    [tuple(r[c.name] for c in schema) for r in rows], schema
).createOrReplaceTempView("locations_src")

# COMMAND ----------

display(spark.sql(build_dim_location_merge(f"{catalog}.gold.dim_location", "locations_src")))
display(spark.table(f"{catalog}.gold.dim_location"))
