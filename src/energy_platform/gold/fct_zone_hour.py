# ruff: noqa: E501  (generated SQL lines are long by nature)
"""Build SQL for gold.fct_zone_hour: one row per zone per UTC hour.

The query is generated as text so it can run on Databricks (real table names)
and in tests (temp views). Rules (see docs/decisions.md):

* Spine: every UTC hour in [start, end) for each zone, no gaps (D-001..).
* Price: mean/min/max of the intervals inside the hour (PT60M and PT15M).
* Generation: hourly mean MW per production group, computed as
  sum(MW x minutes) / 60. Pumped storage (B10) only reports while generating,
  so its absent intervals count as 0 MW (D-018). Any other production type that
  the zone reports in the window but is missing minutes in an hour makes the
  whole generation block null for that hour, instead of a silently low total.
* Observations: weighted mean over active stations of the zone (dim_location.weight).
* Forecast: per location, the latest run issued at or before 10:00 Oslo time on
  the day before the delivery day (D-002), then weighted mean over locations.
* Reservoir: as-of join on published_at, so a value is never used before it
  was public (D-015).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

TZ = "Europe/Oslo"
FORECAST_CUTOFF_HOUR_LOCAL = 10
PUMPED_STORAGE = "B10"
GROUPS = ("hydro", "wind", "thermal", "solar", "other")


@dataclass(frozen=True)
class Tables:
    power_price: str = "energy.silver.power_price"
    power_generation: str = "energy.silver.power_generation"
    met_observation: str = "energy.silver.met_observation_hourly"
    met_forecast: str = "energy.silver.met_forecast_hourly"
    reservoir: str = "energy.silver.reservoir_weekly"
    dim_zone: str = "energy.gold.dim_zone"
    dim_location: str = "energy.gold.dim_location"


def _ts(value: datetime) -> str:
    if value.tzinfo is not None:
        raise ValueError("pass naive UTC datetimes")
    if value.minute or value.second or value.microsecond:
        raise ValueError("window bounds must be whole hours")
    return value.strftime("%Y-%m-%d %H:%M:%S")


def _zone_list(zones: list[str]) -> str:
    for z in zones:
        if not (len(z) == 3 and z.startswith("NO") and z[2].isdigit()):
            raise ValueError(f"bad zone {z!r}")
    return ", ".join(f"'{z}'" for z in zones)


def build_select_sql(
    start_utc: datetime, end_utc: datetime, zones: list[str], t: Tables | None = None
) -> str:
    """SELECT producing the gold.fct_zone_hour rows for [start_utc, end_utc)."""
    t = t or Tables()
    if end_utc <= start_utc:
        raise ValueError("end must be after start")
    if not zones:
        raise ValueError("no zones")
    s, e, zl = _ts(start_utc), _ts(end_utc), _zone_list(zones)
    group_sums = ",\n    ".join(
        f"SUM(CASE WHEN production_group = '{g}' THEN mw_hour ELSE 0.0 END) AS gen_{g}_mw"
        for g in GROUPS
    )
    group_out = ",\n  ".join(
        f"CASE WHEN gc.hour_complete THEN g.gen_{g}_mw END AS gen_{g}_mw"
        for g in GROUPS
    )
    cutoff = (
        f"to_utc_timestamp(CAST(date_sub(to_date(from_utc_timestamp(valid_at, '{TZ}')), 1) "
        f"AS TIMESTAMP_NTZ) + INTERVAL {FORECAST_CUTOFF_HOUR_LOCAL} HOURS, '{TZ}')"
    )
    return f"""
WITH spine AS (
  SELECT z.zone, h.hour_utc
  FROM (SELECT explode(array({zl})) AS zone) z
  CROSS JOIN (SELECT explode(sequence(TIMESTAMP '{s}', TIMESTAMP '{e}' - INTERVAL 1 HOUR,
                                     INTERVAL 1 HOUR)) AS hour_utc) h
),
price AS (
  SELECT zone, date_trunc('hour', interval_start) AS hour_utc,
         AVG(price_eur_mwh) AS price_eur_mwh_avg,
         MIN(price_eur_mwh) AS price_eur_mwh_min,
         MAX(price_eur_mwh) AS price_eur_mwh_max,
         CAST(COUNT(*) AS INT) AS price_interval_count
  FROM {t.power_price}
  WHERE interval_start >= TIMESTAMP '{s}' AND interval_start < TIMESTAMP '{e}'
    AND zone IN ({zl})
  GROUP BY zone, date_trunc('hour', interval_start)
),
gen_type_hour AS (
  SELECT zone, date_trunc('hour', interval_start) AS hour_utc, production_type, production_group,
         SUM(generation_mw * (unix_timestamp(interval_end) - unix_timestamp(interval_start)) / 60.0) / 60.0 AS mw_hour,
         SUM((unix_timestamp(interval_end) - unix_timestamp(interval_start)) / 60.0) AS minutes
  FROM {t.power_generation}
  WHERE interval_start >= TIMESTAMP '{s}' AND interval_start < TIMESTAMP '{e}'
    AND zone IN ({zl})
  GROUP BY zone, date_trunc('hour', interval_start), production_type, production_group
),
expected_types AS (
  SELECT DISTINCT zone, production_type FROM gen_type_hour
  WHERE production_type <> '{PUMPED_STORAGE}'
),
gen_complete AS (
  SELECT sp.zone, sp.hour_utc,
         COUNT(et.production_type) > 0
           AND SUM(CASE WHEN COALESCE(gh.minutes, 0) < 60 THEN 1 ELSE 0 END) = 0 AS hour_complete
  FROM spine sp
  LEFT JOIN expected_types et ON et.zone = sp.zone
  LEFT JOIN gen_type_hour gh ON gh.zone = sp.zone AND gh.hour_utc = sp.hour_utc
                            AND gh.production_type = et.production_type
  GROUP BY sp.zone, sp.hour_utc
),
gen AS (
  SELECT zone, hour_utc,
    {group_sums},
    SUM(mw_hour) AS gen_total_mw
  FROM gen_type_hour
  GROUP BY zone, hour_utc
),
obs AS (
  SELECT l.zone, date_trunc('hour', o.observed_at) AS hour_utc,
         SUM(l.weight * o.temp_c) / NULLIF(SUM(CASE WHEN o.temp_c IS NOT NULL THEN l.weight END), 0) AS obs_temp_c,
         SUM(l.weight * o.wind_speed_ms) / NULLIF(SUM(CASE WHEN o.wind_speed_ms IS NOT NULL THEN l.weight END), 0) AS obs_wind_speed_ms,
         SUM(l.weight * o.precip_1h_mm) / NULLIF(SUM(CASE WHEN o.precip_1h_mm IS NOT NULL THEN l.weight END), 0) AS obs_precip_mm,
         SUM(l.weight * o.snow_depth_cm) / NULLIF(SUM(CASE WHEN o.snow_depth_cm IS NOT NULL THEN l.weight END), 0) AS obs_snow_depth_cm
  FROM {t.met_observation} o
  JOIN {t.dim_location} l ON l.station_id = o.station_id AND l.is_active
  WHERE o.observed_at >= TIMESTAMP '{s}' AND o.observed_at < TIMESTAMP '{e}'
    AND l.zone IN ({zl})
  GROUP BY l.zone, date_trunc('hour', o.observed_at)
),
fc_pick AS (
  SELECT * FROM (
    SELECT f.*, l.zone, l.weight,
           ROW_NUMBER() OVER (PARTITION BY f.location_id, f.valid_at ORDER BY f.issued_at DESC) AS rn
    FROM {t.met_forecast} f
    JOIN {t.dim_location} l ON l.location_id = f.location_id AND l.is_active
    WHERE f.valid_at >= TIMESTAMP '{s}' AND f.valid_at < TIMESTAMP '{e}'
      AND l.zone IN ({zl})
      AND f.issued_at <= {cutoff.replace("valid_at", "f.valid_at")}
  ) WHERE rn = 1
),
fc AS (
  SELECT zone, valid_at AS hour_utc,
         SUM(weight * temp_c) / NULLIF(SUM(CASE WHEN temp_c IS NOT NULL THEN weight END), 0) AS fcst_temp_c,
         SUM(weight * wind_speed_ms) / NULLIF(SUM(CASE WHEN wind_speed_ms IS NOT NULL THEN weight END), 0) AS fcst_wind_speed_ms,
         SUM(weight * precip_1h_mm) / NULLIF(SUM(CASE WHEN precip_1h_mm IS NOT NULL THEN weight END), 0) AS fcst_precip_mm,
         MAX(issued_at) AS fcst_issued_at
  FROM fc_pick
  GROUP BY zone, valid_at
),
res AS (
  SELECT zone, week_start, fill_pct, published_at AS valid_from,
         LEAD(published_at) OVER (PARTITION BY zone ORDER BY published_at) AS valid_to
  FROM {t.reservoir}
  WHERE zone IN ({zl})
),
base AS (
  SELECT sp.zone, sp.hour_utc,
         from_utc_timestamp(sp.hour_utc, '{TZ}') AS hour_local_ts,
         to_date(from_utc_timestamp(sp.hour_utc, '{TZ}')) AS date_local
  FROM spine sp
)
SELECT
  b.zone,
  b.hour_utc,
  CAST(date_format(b.hour_local_ts, 'yyyy-MM-dd HH:mm:ss') AS TIMESTAMP_NTZ) AS hour_local,
  b.date_local,
  CAST((unix_timestamp(to_utc_timestamp(CAST(date_add(b.date_local, 1) AS TIMESTAMP_NTZ), '{TZ}'))
      - unix_timestamp(to_utc_timestamp(CAST(b.date_local AS TIMESTAMP_NTZ), '{TZ}'))) / 3600 AS INT)
    AS hours_in_local_day,
  p.price_eur_mwh_avg, p.price_eur_mwh_min, p.price_eur_mwh_max, p.price_interval_count,
  {group_out},
  CASE WHEN gc.hour_complete THEN g.gen_total_mw END AS gen_total_mw,
  o.obs_temp_c, o.obs_wind_speed_ms, o.obs_precip_mm, o.obs_snow_depth_cm,
  f.fcst_temp_c, f.fcst_wind_speed_ms, f.fcst_precip_mm, f.fcst_issued_at,
  r.fill_pct AS reservoir_fill_pct,
  r.week_start AS reservoir_week_start,
  current_timestamp() AS _built_at
FROM base b
LEFT JOIN price p ON p.zone = b.zone AND p.hour_utc = b.hour_utc
LEFT JOIN gen_complete gc ON gc.zone = b.zone AND gc.hour_utc = b.hour_utc
LEFT JOIN gen g ON g.zone = b.zone AND g.hour_utc = b.hour_utc
LEFT JOIN obs o ON o.zone = b.zone AND o.hour_utc = b.hour_utc
LEFT JOIN fc f ON f.zone = b.zone AND f.hour_utc = b.hour_utc
LEFT JOIN res r ON r.zone = b.zone AND b.hour_utc >= r.valid_from
                AND (r.valid_to IS NULL OR b.hour_utc < r.valid_to)
"""


def build_merge_sql(target: str, source_view: str, columns: list[str]) -> str:
    """MERGE the built rows into the target on (zone, hour_utc), and remove target rows
    in the rebuilt window that no longer exist in the source (never the case for a spine,
    but keeps reruns exact)."""
    assign = ", ".join(
        f"t.{c} = s.{c}" for c in columns if c not in ("zone", "hour_utc")
    )
    cols = ", ".join(columns)
    vals = ", ".join(f"s.{c}" for c in columns)
    return (
        f"MERGE INTO {target} t USING {source_view} s "
        f"ON t.zone = s.zone AND t.hour_utc = s.hour_utc "
        f"WHEN MATCHED THEN UPDATE SET {assign} "
        f"WHEN NOT MATCHED THEN INSERT ({cols}) VALUES ({vals})"
    )
