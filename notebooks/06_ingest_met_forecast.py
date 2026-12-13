# Databricks notebook source
# MAGIC %md
# MAGIC # 06 Collect MET forecasts
# MAGIC Fetches the latest forecast for every active location into the bronze raw Volume.
# MAGIC Run it every few hours: MET forecasts cannot be fetched for past runs.
# MAGIC The caching state (Expires and Last-Modified per location) lives in the checkpoints Volume,
# MAGIC so a run before the previous response expires makes no request.

# COMMAND ----------

import os
import sys

repo_root = os.path.abspath(os.path.join(os.getcwd(), ".."))
for path in (repo_root, os.path.join(repo_root, "src")):
    if path not in sys.path:
        sys.path.insert(0, path)

# COMMAND ----------

import os
root = os.path.abspath(os.path.join(os.getcwd(), ".."))
print("repo root:", root)
print("top level:", sorted(os.listdir(root)))
config_dir = os.path.join(root, "config")
print("config exists:", os.path.isdir(config_dir))
if os.path.isdir(config_dir):
    print("config files:", os.listdir(config_dir))

# COMMAND ----------

dbutils.widgets.text("catalog", "energy")
dbutils.widgets.text("met_user_agent", "")  # app name and a contact, required by MET

# COMMAND ----------

from ingestion.met_forecast import run

catalog = dbutils.widgets.get("catalog")
user_agent = dbutils.widgets.get("met_user_agent").strip()
if not user_agent:
    raise ValueError("Set the met_user_agent widget: your app name and a contact, as MET requires")

paths = run(
    locations_path=os.path.join(repo_root, "config", "locations.csv"),
    out_dir=f"/Volumes/{catalog}/bronze/raw",
    state_path=f"/Volumes/{catalog}/bronze/checkpoints/met_forecast_state.json",
    user_agent=user_agent,
)
print(f"wrote {len(paths)} new forecast files")

# COMMAND ----------

dbutils.fs.ls("/Volumes/energy/bronze/raw/met/locationforecast")