# Databricks notebook source
# MAGIC %md
# MAGIC # 31 Gold: dim_zone
# MAGIC Loads config/zones.csv into gold.dim_zone. Running it twice changes nothing.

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

from energy_platform.gold.dim_zone import build_dim_zone_merge, read_zones

catalog = dbutils.widgets.get("catalog")
rows = read_zones(os.path.join(repo_root, "config", "zones.csv"))
schema = T.StructType(
    [
        T.StructField("zone", T.StringType(), False),
        T.StructField("zone_name", T.StringType(), False),
        T.StructField("eic_code", T.StringType(), False),
        T.StructField("nve_area_id", T.IntegerType(), False),
    ]
)
spark.createDataFrame([tuple(r[c.name] for c in schema) for r in rows], schema).createOrReplaceTempView(
    "zones_src"
)

# COMMAND ----------
display(spark.sql(build_dim_zone_merge(f"{catalog}.gold.dim_zone", "zones_src")))
display(spark.table(f"{catalog}.gold.dim_zone").orderBy("zone"))
