# Databricks notebook source
# MAGIC %md
# MAGIC # 40 Ops: freshness monitor
# MAGIC Checks how recent the latest data is in every layer, writes the result to `energy.ops.freshness_result`, and **fails the task if any dataset is FAIL**
# MAGIC (so the job's failure notification fires). WARN is recorded and printed but does not fail.
# MAGIC Runs in its own job (`data-monitor`), not inside `daily-pipeline`, so it still runs when the pipeline itself breaks.

# COMMAND ----------
import os
import sys
from datetime import datetime, timezone

sys.path.append(os.path.abspath(os.path.join(os.getcwd(), "..", "src")))

from energy_platform.ops.freshness import (
    FAIL,
    RULES,
    WARN,
    OpsTables,
    build_latest_sql,
    evaluate_rows,
)

spark.conf.set("spark.sql.session.timeZone", "UTC")
t = OpsTables()
zones = sorted(
    r.zone
    for r in spark.sql(f"SELECT DISTINCT zone FROM {t.dim_location} WHERE is_active").collect()
)
assert zones, "no active locations, so no zones to monitor"
now = datetime.now(timezone.utc)
print("Zones:", zones, "| checked at", now.isoformat())

# COMMAND ----------
results = []
for rule in RULES:
    rows = [(r.zone, r.latest_epoch) for r in spark.sql(build_latest_sql(rule, t, zones)).collect()]
    results += evaluate_rows(rule, rows, zones, now)

out = [(now, r.dataset, r.zone, r.latest_utc, r.age_hours, r.status, r.detail) for r in results]
schema = "checked_at timestamp, dataset string, zone string, latest_utc timestamp, age_hours double, status string, detail string"
spark.createDataFrame(out, schema).write.mode("append").saveAsTable("energy.ops.freshness_result")
display(spark.createDataFrame(out, schema))

# COMMAND ----------
failed = [r for r in results if r.status == FAIL]
warned = [r for r in results if r.status == WARN]
for r in warned:
    print(f"WARN {r.dataset} {r.zone or ''}: {r.detail}")
if failed:
    raise RuntimeError(
        "Freshness FAIL: " + "; ".join(f"{r.dataset} {r.zone or ''}: {r.detail}" for r in failed)
    )
print("Freshness OK" + (f" with {len(warned)} warning(s)" if warned else ""))
