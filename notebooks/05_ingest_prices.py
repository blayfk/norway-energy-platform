# Databricks notebook source
# /// script
# [tool.databricks.environment]
# environment_version = "6"
# ///
# MAGIC %md
# MAGIC 05 Ingest day-ahead prices
# MAGIC Fetches raw price files from hvakosterstrommen.no into the bronze raw Volume.
# MAGIC
# MAGIC Leave start and end blank for the daily default: two days back through tomorrow. Reruns are safe, because silver deduplicates with MERGE.
# MAGIC
# MAGIC import os import sys
# MAGIC
# MAGIC Make the repo's ingestion and src packages importable (this notebook lives in notebooks/).

# COMMAND ----------

import os
import sys

# Make the repo's `ingestion` and `src` packages importable (this notebook lives in notebooks/).
repo_root = os.path.abspath(os.path.join(os.getcwd(), ".."))
for path in (repo_root, os.path.join(repo_root, "src")):
    if path not in sys.path:
        sys.path.insert(0, path)


# import os
root = "/Volumes/energy/bronze/raw/hvakosterstrommen/day_ahead_prices"
print(sum(len(files) for _, _, files in os.walk(root)), "files so far")

# COMMAND ----------

dbutils.widgets.text("catalog", "energy")
dbutils.widgets.text("zone", "NO2")
dbutils.widgets.text("start", "")  # YYYY-MM-DD, blank = default first "start", "2026-11-01"
dbutils.widgets.text("end", "")  # YYYY-MM-DD, blank = default first  "end" "2026-11-30"

# COMMAND ----------

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from ingestion.hvakosterstrommen import run

catalog = dbutils.widgets.get("catalog")
zone = dbutils.widgets.get("zone")
today = datetime.now(ZoneInfo("Europe/Oslo")).date()
start_text, end_text = dbutils.widgets.get("start"), dbutils.widgets.get("end")
start = date.fromisoformat(start_text) if start_text else today - timedelta(days=2)
end = date.fromisoformat(end_text) if end_text else today + timedelta(days=1)

raw_dir = f"/Volumes/{catalog}/bronze/raw"
paths = run(zone, start, end, raw_dir)
print(f"{zone}: wrote {len(paths)} files for {start} to {end} under {raw_dir}")
