# Databricks notebook source
# /// script
# [tool.databricks.environment]
# environment_version = "6"
# ///
# MAGIC %md
# MAGIC # 50 Model: baseline day-ahead price backtest
# MAGIC Reads `gold.fct_zone_hour`, runs a rolling-origin backtest of naive and ridge models, and writes
# MAGIC `gold.model_prediction` (rebuilt in full) and `gold.model_metric` (appended, history kept).
# MAGIC Information rule: predictions for day D use only what was known at 10:00 Oslo on D-1 (see `docs/modeling.md`).

# COMMAND ----------

import os
import sys
from datetime import datetime, timezone

import pandas as pd

sys.path.append(os.path.abspath(os.path.join(os.getcwd(), "..", "src")))

from energy_platform.models.price_baseline import (
    REQUIRED_COLUMNS,
    WEATHER_MODELS,
    backtest,
    build_frame,
    metrics,
)

spark.conf.set("spark.sql.session.timeZone", "UTC")

# COMMAND ----------

cols = ", ".join(REQUIRED_COLUMNS)
fct = spark.sql(f"SELECT {cols} FROM energy.gold.fct_zone_hour").toPandas()
print(f"{len(fct)} rows, {fct['zone'].nunique()} zone(s)")

frame = build_frame(fct)
# Only score hours that have already happened and have a price.
now_naive = pd.Timestamp(datetime.now(timezone.utc)).tz_localize(None)
frame = frame[frame["hour_utc"] < now_naive]
pred = backtest(frame)
assert not pred.empty, "not enough history for the backtest (needs about 4 weeks of prices)"
# Two comparable scopes: all days (models without weather) and only days that have a stored forecast.
no_weather = tuple(m for m in pred["model"].unique() if m not in WEATHER_MODELS)
scores = pd.concat(
    [
        metrics(pred, models=no_weather).assign(scope="all_days"),
        metrics(pred).assign(scope="forecast_days"),
    ],
    ignore_index=True,
)
print(scores.to_string(index=False))

# COMMAND ----------

run_at = datetime.now(timezone.utc)
data_through = pred["date_local"].max().date()

spark.sql("DELETE FROM energy.gold.model_prediction")
(
    spark.createDataFrame(pred.assign(date_local=pred["date_local"].dt.date))
    .select("zone", "model", "hour_utc", "date_local", "y_true", "y_pred")
    .write.mode("append")
    .saveAsTable("energy.gold.model_prediction")
)

m = scores.assign(run_at=pd.Timestamp(run_at).tz_localize(None), data_through=data_through)
m["n_hours"] = m["n_hours"].astype("int64")
(
    spark.createDataFrame(m)
    .select(
        "run_at",
        "data_through",
        "scope",
        "zone",
        "model",
        "n_hours",
        "mae",
        "rmse",
        "bias",
        "mae_vs_baseline_pct",
    )
    .write.mode("append")
    .saveAsTable("energy.gold.model_metric")
)
display(spark.sql("SELECT * FROM energy.gold.v_model_metric_latest ORDER BY scope, zone, mae"))
