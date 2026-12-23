# Databricks notebook source
# MAGIC %md
# MAGIC # 09 Ingest ENTSO-E generation per production type
# MAGIC One request per Oslo calendar day for the zone. Leave `start` and `end` blank for the
# MAGIC daily default: the last three days through today (realised data is revised later).
# MAGIC `end` is exclusive.

# COMMAND ----------
import os
import sys

repo_root = os.path.abspath(os.path.join(os.getcwd(), ".."))
for path in (repo_root, os.path.join(repo_root, "src")):
    if path not in sys.path:
        sys.path.insert(0, path)

# COMMAND ----------
dbutils.widgets.text("catalog", "energy")
dbutils.widgets.text("zone", "NO2")
dbutils.widgets.text("entsoe_token", "")
dbutils.widgets.text("start", "")  # YYYY-MM-DD, blank = default
dbutils.widgets.text("end", "")  # YYYY-MM-DD, exclusive, blank = default

# COMMAND ----------
from datetime import date, datetime, timedelta, timezone

from ingestion.entsoe import run

catalog = dbutils.widgets.get("catalog")
zone = dbutils.widgets.get("zone")
token = dbutils.widgets.get("entsoe_token").strip()
if not token:
    raise ValueError("Set the entsoe_token widget")

today = datetime.now(timezone.utc).date()
start_text, end_text = dbutils.widgets.get("start"), dbutils.widgets.get("end")
start = date.fromisoformat(start_text) if start_text else today - timedelta(days=3)
end = date.fromisoformat(end_text) if end_text else today + timedelta(days=1)

paths = run(
    zone,
    start,
    end,
    f"/Volumes/{catalog}/bronze/raw",
    zones_path=os.path.join(repo_root, "config", "zones.csv"),
    token=token,
)
print(f"{zone}: wrote {len(paths)} files for {start} to {end} (end exclusive)")
