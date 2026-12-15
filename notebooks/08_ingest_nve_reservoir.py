# Databricks notebook source
# MAGIC %md
# MAGIC # 08 Ingest NVE reservoir statistics
# MAGIC The endpoint returns the whole history on every call, so a response is only stored when
# MAGIC its content changed since the last stored one (about once a week, after NVE publishes on
# MAGIC Wednesdays at 13:00 Oslo time). Running it daily is cheap and safe.

# COMMAND ----------
import os
import sys

repo_root = os.path.abspath(os.path.join(os.getcwd(), ".."))
for path in (repo_root, os.path.join(repo_root, "src")):
    if path not in sys.path:
        sys.path.insert(0, path)

# COMMAND ----------
dbutils.widgets.text("catalog", "energy")
dbutils.widgets.text("nve_url", "")  # blank = the default endpoint in ingestion/nve_reservoir.py

# COMMAND ----------
from ingestion.nve_reservoir import DEFAULT_URL, run

catalog = dbutils.widgets.get("catalog")
url = dbutils.widgets.get("nve_url").strip() or DEFAULT_URL
paths = run(
    out_dir=f"/Volumes/{catalog}/bronze/raw",
    state_path=f"/Volumes/{catalog}/bronze/checkpoints/nve_reservoir_state.json",
    url=url,
)
print(f"wrote {len(paths)} new reservoir files" if paths else "reservoir data unchanged")
