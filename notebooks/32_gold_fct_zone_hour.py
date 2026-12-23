# Databricks notebook source
# MAGIC %md
# MAGIC # 32 Gold: fct_zone_hour
# MAGIC One row per zone per UTC hour. Idempotent: rebuilds the window with MERGE, so it can be re-run or used for backfill.
# MAGIC
# MAGIC Parameters (notebook parameters panel): `start` and `end` are UTC dates (yyyy-mm-dd, end exclusive). Leave both empty for the
# MAGIC default rebuild window: the last 14 days up to the end of tomorrow. `zones` is a comma list; empty means every zone that has prices.

# COMMAND ----------
import os
import sys
from datetime import UTC, datetime, timedelta

# Same pattern as the other notebooks: make src/ importable from the Git folder.
sys.path.append(os.path.abspath(os.path.join(os.getcwd(), "..", "src")))

from energy_platform.gold.fct_zone_hour import Tables, build_merge_sql, build_select_sql

spark.conf.set("spark.sql.session.timeZone", "UTC")

dbutils.widgets.text("start", "")
dbutils.widgets.text("end", "")
dbutils.widgets.text("zones", "")
start_s, end_s, zones_s = (
    dbutils.widgets.get(n).strip() for n in ("start", "end", "zones")
)

#today = datetime.utcnow().date()
today = datetime.now(UTC).date()
start = (
    datetime.fromisoformat(start_s)
    if start_s
    else datetime.combine(today - timedelta(days=14), datetime.min.time())
)
end = (
    datetime.fromisoformat(end_s)
    if end_s
    else datetime.combine(today + timedelta(days=2), datetime.min.time())
)
if zones_s:
    zones = [z.strip().upper() for z in zones_s.split(",") if z.strip()]
else:
    zones = sorted(
        r.zone
        for r in spark.sql(
            "SELECT DISTINCT zone FROM energy.silver.power_price"
        ).collect()
    )
print(f"Window {start} to {end} (UTC), zones {zones}")
assert zones, "no zones with price data"

# COMMAND ----------
TARGET = "energy.gold.fct_zone_hour"
columns = [f.name for f in spark.table(TARGET).schema.fields]
CHUNK = timedelta(days=31)  # keeps backfill queries small

cur, total = start, 0
while cur < end:
    nxt = min(cur + CHUNK, end)
    sql = build_select_sql(cur, nxt, zones, Tables())
    spark.sql(sql).createOrReplaceTempView("fct_zone_hour_new")
    spark.sql(build_merge_sql(TARGET, "fct_zone_hour_new", columns))
    n = spark.sql("SELECT COUNT(*) AS n FROM fct_zone_hour_new").first().n
    total += n
    print(f"{cur:%Y-%m-%d} to {nxt:%Y-%m-%d}: {n} rows merged")
    cur = nxt
print("Total rows merged:", total)

# COMMAND ----------
display(
    spark.sql(f"""
  SELECT zone, COUNT(*) AS hours, MIN(hour_utc) AS first_hour, MAX(hour_utc) AS last_hour,
         ROUND(100 * AVG(CAST(price_eur_mwh_avg IS NOT NULL AS INT)), 1) AS pct_price,
         ROUND(100 * AVG(CAST(gen_total_mw IS NOT NULL AS INT)), 1) AS pct_generation,
         ROUND(100 * AVG(CAST(obs_temp_c IS NOT NULL AS INT)), 1) AS pct_observed,
         ROUND(100 * AVG(CAST(fcst_temp_c IS NOT NULL AS INT)), 1) AS pct_forecast,
         ROUND(100 * AVG(CAST(reservoir_fill_pct IS NOT NULL AS INT)), 1) AS pct_reservoir
  FROM {TARGET} GROUP BY zone ORDER BY zone""")
)
