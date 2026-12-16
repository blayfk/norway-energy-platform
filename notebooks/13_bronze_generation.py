# Databricks notebook source
# MAGIC %md
# MAGIC # 13 Bronze load: ENTSO-E generation files
# MAGIC Auto Loader reads each new raw XML file into a Delta table as one text value, unchanged.

# COMMAND ----------
dbutils.widgets.text("catalog", "energy")

# COMMAND ----------
from pyspark.sql import functions as F

catalog = dbutils.widgets.get("catalog")
source_dir = f"/Volumes/{catalog}/bronze/raw/entsoe/generation_per_type"
checkpoint = f"/Volumes/{catalog}/bronze/checkpoints/entsoe_generation_raw"
target = f"{catalog}.bronze.entsoe_generation_raw"

stream = (
    spark.readStream.format("cloudFiles")
    .option("cloudFiles.format", "binaryFile")
    .option("pathGlobFilter", "*.xml")
    .load(source_dir)
    .select(
        F.col("path").alias("_source_file"),
        F.col("content").cast("string").alias("value"),
        F.current_timestamp().alias("_ingested_at"),
    )
)
query = (
    stream.writeStream.option("checkpointLocation", checkpoint)
    .trigger(availableNow=True)
    .toTable(target)
)
query.awaitTermination()

# COMMAND ----------
display(spark.sql(f"SELECT count(*) AS files, max(_ingested_at) AS latest_load FROM {target}"))
