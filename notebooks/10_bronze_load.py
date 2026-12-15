# Databricks notebook source
# /// script
# [tool.databricks.environment]
# environment_version = "6"
# ///
# MAGIC %md
# MAGIC # 10 Bronze load: hvakosterstrommen prices
# MAGIC Auto Loader reads new raw files from the Volume into a Delta table, unchanged.
# MAGIC It adds only the source file path and the load time.

# COMMAND ----------

dbutils.widgets.text("catalog", "energy")

# COMMAND ----------

from pyspark.sql import functions as F

catalog = dbutils.widgets.get("catalog")
raw_root = f"/Volumes/{catalog}/bronze/raw/hvakosterstrommen/day_ahead_prices"
checkpoint_root = f"/Volumes/{catalog}/bronze/checkpoints/hvakosterstrommen_price_raw"
target = f"{catalog}.bronze.hvakosterstrommen_price_raw"

stream = (
    spark.readStream.format("cloudFiles")
    .option("cloudFiles.format", "json")
    .option("multiLine", "true")  # each file is one JSON array of price records
    .option("cloudFiles.inferColumnTypes", "true")
    .option("cloudFiles.schemaLocation", f"{checkpoint_root}/schema")
    .load(raw_root)
    .withColumn("_source_file", F.col("_metadata.file_path"))
    .withColumn("_ingested_at", F.current_timestamp())
)

query = (
    stream.writeStream.option("checkpointLocation", f"{checkpoint_root}/checkpoint")
    .option("mergeSchema", "true")
    .trigger(availableNow=True)
    .toTable(target)
)
query.awaitTermination()

# COMMAND ----------

display(spark.sql(f"SELECT count(*) AS rows, count(DISTINCT _source_file) AS files FROM {target}"))
