# Databricks notebook source
# MAGIC %md
# MAGIC # 41 Ops: quality assertions
# MAGIC Runs the SQL assertions in `energy_platform.ops.quality`, stores the violation counts in `energy.ops.dq_result`,
# MAGIC and fails the task if any `error` assertion has violations. `warn` assertions are recorded only.
# MAGIC Last task of `daily-pipeline`, after `gold_fct_zone_hour`.

# COMMAND ----------
import os
import sys
from datetime import datetime, timezone

sys.path.append(os.path.abspath(os.path.join(os.getcwd(), "..", "src")))

from energy_platform.ops.quality import build_assertions

spark.conf.set("spark.sql.session.timeZone", "UTC")
now = datetime.now(timezone.utc)

# COMMAND ----------
rows, failed = [], []
for a in build_assertions():
    n = spark.sql(a.sql).first().n
    status = "OK" if n == 0 else ("FAIL" if a.severity == "error" else "WARN")
    rows.append((now, a.name, a.severity, int(n), status, a.description))
    if status == "FAIL":
        failed.append(f"{a.name} ({n})")

schema = "checked_at timestamp, assertion string, severity string, violations bigint, status string, description string"
df = spark.createDataFrame(rows, schema)
df.write.mode("append").saveAsTable("energy.ops.dq_result")
display(df.orderBy("status", "assertion"))

# COMMAND ----------
if failed:
    raise RuntimeError("Quality assertions failed: " + ", ".join(failed))
print("All error-level assertions passed")
