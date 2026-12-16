# Databricks notebook source
# MAGIC %md
# MAGIC # 07 Ingest Frost observations
# MAGIC Fetches hourly observations for every active station into the bronze raw Volume.
# MAGIC Leave `start` and `end` blank for the daily default: the last three days through today,
# MAGIC which also picks up late corrections. `end` is exclusive.

# COMMAND ----------

import os
import sys

repo_root = os.path.abspath(os.path.join(os.getcwd(), ".."))
for path in (repo_root, os.path.join(repo_root, "src")):
    if path not in sys.path:
        sys.path.insert(0, path)

# COMMAND ----------

dbutils.widgets.text("catalog", "energy")
dbutils.widgets.text("frost_client_id", "")
dbutils.widgets.text("start", "")  # YYYY-MM-DD, blank = default
dbutils.widgets.text("end", "")  # YYYY-MM-DD, exclusive, blank = default

# COMMAND ----------

from datetime import date, datetime, timedelta, timezone

from ingestion.frost_observations import run

catalog = dbutils.widgets.get("catalog")
client_id = dbutils.widgets.get("frost_client_id").strip()
if not client_id:
    raise ValueError("Set the frost_client_id widget")

today = datetime.now(timezone.utc).date()
start_text, end_text = dbutils.widgets.get("start"), dbutils.widgets.get("end")
start = date.fromisoformat(start_text) if start_text else today - timedelta(days=3)
end = date.fromisoformat(end_text) if end_text else today + timedelta(days=1)

paths = run(
    locations_path=os.path.join(repo_root, "config", "locations.csv"),
    start=start,
    end=end,
    out_dir=f"/Volumes/{catalog}/bronze/raw",
    client_id=client_id,
)
print(f"wrote {len(paths)} files for {start} to {end} (end exclusive)")
