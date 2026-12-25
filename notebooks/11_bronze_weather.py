# Databricks notebook source
# /// script
# [tool.databricks.environment]
# environment_version = "6"
# ///
# MAGIC %md
# MAGIC # 11 Bronze load: MET forecasts and Frost observations
# MAGIC Auto Loader reads each new raw file into a Delta table as one text value, unchanged,
# MAGIC with its file path and load time. Parsing happens in silver, so a change in an API's
# MAGIC response can never break the raw layer.

# COMMAND ----------

dbutils.widgets.text("catalog", "energy")

# COMMAND ----------

from pyspark.sql import functions as F

catalog = dbutils.widgets.get("catalog")
raw_root = f"/Volumes/{catalog}/bronze/raw"
checkpoint_root = f"/Volumes/{catalog}/bronze/checkpoints"


def load_bronze(source_dir, checkpoint_name, target):
    stream = (
        spark.readStream.format("cloudFiles")
        .option("cloudFiles.format", "binaryFile")
        .load(source_dir)
        .select(
            F.col("path").alias("_source_file"),
            F.col("content").cast("string").alias("value"),
            F.current_timestamp().alias("_ingested_at"),
        )
    )
    query = (
        stream.writeStream.option("checkpointLocation", f"{checkpoint_root}/{checkpoint_name}")
        .trigger(availableNow=True)
        .toTable(target)
    )
    query.awaitTermination()
    display(
        spark.sql(f"SELECT count(*) AS rows, count(DISTINCT _source_file) AS files FROM {target}")
    )


# COMMAND ----------

load_bronze(
    f"{raw_root}/met/locationforecast", "met_forecast_raw", f"{catalog}.bronze.met_forecast_raw"
)

# COMMAND ----------

load_bronze(
    f"{raw_root}/frost/observations",
    "frost_observation_raw",
    f"{catalog}.bronze.frost_observation_raw",
)
