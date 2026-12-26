# Databricks notebook source
# /// script
# [tool.databricks.environment]
# environment_version = "6"
# ///
# MAGIC %md
# MAGIC # Check D-018: is a missing pumped-storage (B10) value the same as "pumping"?
# MAGIC
# MAGIC Reads the stored ENTSO-E A75 files and, for each quarter-hour, counts whether ENTSO-E
# MAGIC delivered a B10 *generation* value, a B10 *consumption* (pumping) value, both or neither.
# MAGIC
# MAGIC * Many `consumption_only` and almost no `neither`: gaps are pumping, 0 MW is right (D-018 confirmed).
# MAGIC * Many `neither`: gaps are missing data, 0 MW would hide a problem (D-018 must change).
# MAGIC * `curve_types` other than A01 would mean unchanged values are left out, which is a third explanation.

# COMMAND ----------

dbutils.widgets.text("zone", "NO2")
dbutils.widgets.text("raw_path", "/Volumes/energy/bronze/raw/entsoe/generation_per_type")
dbutils.widgets.text("start_day", "")  # first Oslo day to include, yyyy-mm-dd, blank = all
dbutils.widgets.text("end_day", "")  # last Oslo day to include, blank = all

# COMMAND ----------

import os
import re
import sys
from datetime import datetime, timedelta, timezone

import pandas as pd

# Same pattern as the other notebooks: make src/ importable from the Git folder.
sys.path.append(os.path.abspath(os.path.join(os.getcwd(), "..", "src")))

from energy_platform.analysis.pumped_storage import b10_intervals, classify, expected_intervals

zone = dbutils.widgets.get("zone")
raw_path = dbutils.widgets.get("raw_path")
start_day = dbutils.widgets.get("start_day")
end_day = dbutils.widgets.get("end_day")

files = (
    spark.read.format("binaryFile")
    .option("recursiveFileLookup", "true")
    .option("pathGlobFilter", f"{zone}_*.xml")
    .load(raw_path)
    .select("path", "content")
)
pattern = re.compile(r"/(\d{4})/(\d{2})/(\d{2})/" + zone + r"_(\d{8}T\d{6}Z)\.xml$")
latest = {}  # Oslo day -> (fetch time, content): the newest fetch per day wins
for row in files.collect():
    match = pattern.search(row["path"])
    if not match:
        continue
    day = "-".join(match.group(1, 2, 3))
    if (start_day and day < start_day) or (end_day and day > end_day):
        continue
    if day not in latest or match.group(4) > latest[day][0]:
        latest[day] = (match.group(4), bytes(row["content"]).decode("utf-8"))
print(f"{len(latest)} days of {zone} files")

# COMMAND ----------

rows = []
for day, (_, text) in sorted(latest.items()):
    found = b10_intervals(text)
    if found.window_start is None:
        rows.append({"day": day, "note": "no B10 series in file"})
        continue
    step = timedelta(minutes=15) if "PT15M" in found.resolutions else timedelta(hours=1)
    expected = expected_intervals(found.window_start, found.window_end, step)
    counts = classify(found, expected)
    rows.append(
        {
            "day": day,
            "expected": len(expected),
            **counts,
            "curve_types": ",".join(sorted(found.curve_types)),
            "resolutions": ",".join(sorted(found.resolutions)),
        }
    )
result = pd.DataFrame(rows)
display(result)

# COMMAND ----------

totals = result[["expected", "generation_only", "consumption_only", "both", "neither"]].sum()
print(totals.to_string())
missing_generation = totals["consumption_only"] + totals["neither"]
if missing_generation:
    share = totals["consumption_only"] / missing_generation
    print(f"\nOf the intervals without a B10 generation value, {share:.0%} have a pumping value.")
print(f"Checked at {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC")
