"""Data-quality assertions run after the daily build (week 5).

Each assertion is a SQL query returning one number ``n``: the count of violations.
Severity ``error`` fails the job, ``warn`` is recorded but does not fail it.
"""

from __future__ import annotations

from dataclasses import dataclass

from energy_platform.ops.freshness import OpsTables

TZ = "Europe/Oslo"


@dataclass(frozen=True)
class Assertion:
    name: str
    severity: str  # "error" or "warn"
    description: str
    sql: str


def _hours_in_day(col: str) -> str:
    return (
        f"CAST((unix_timestamp(to_utc_timestamp(CAST(date_add({col}, 1) AS TIMESTAMP_NTZ), '{TZ}'))"
        f" - unix_timestamp(to_utc_timestamp(CAST({col} AS TIMESTAMP_NTZ), '{TZ}'))) / 3600 AS INT)"
    )


def _dup(table: str, keys: str) -> str:
    return f"SELECT COUNT(*) AS n FROM (SELECT {keys} FROM {table} GROUP BY {keys} HAVING COUNT(*) > 1)"


def build_assertions(t: OpsTables | None = None) -> list[Assertion]:
    t = t or OpsTables()
    f = t.fct_zone_hour
    cutoff = f"to_utc_timestamp(CAST(date_sub(date_local, 1) AS TIMESTAMP_NTZ) + INTERVAL 10 HOURS, '{TZ}')"
    group_sum = "gen_hydro_mw + gen_wind_mw + gen_thermal_mw + gen_solar_mw + gen_other_mw"
    return [
        Assertion(
            "silver_price_unique_keys",
            "error",
            "Duplicate (zone, interval_start, resolution) in silver.power_price",
            _dup(t.power_price, "zone, interval_start, resolution"),
        ),
        Assertion(
            "silver_generation_unique_keys",
            "error",
            "Duplicate keys in silver.power_generation",
            _dup(t.power_generation, "zone, interval_start, resolution, production_type"),
        ),
        Assertion(
            "silver_reservoir_unique_keys",
            "error",
            "Duplicate (zone, week_start) in silver.reservoir_weekly",
            _dup(t.reservoir, "zone, week_start"),
        ),
        Assertion(
            "silver_observation_unique_keys",
            "error",
            "Duplicate (station_id, observed_at) in silver.met_observation_hourly",
            _dup(t.met_observation, "station_id, observed_at"),
        ),
        Assertion(
            "silver_forecast_unique_keys",
            "error",
            "Duplicate keys in silver.met_forecast_hourly",
            _dup(t.met_forecast, "location_id, issued_at, valid_at"),
        ),
        Assertion(
            "dim_location_weight_positive",
            "error",
            "Locations with a missing or non-positive weight",
            f"SELECT COUNT(*) AS n FROM {t.dim_location} WHERE weight IS NULL OR weight <= 0",
        ),
        Assertion(
            "dim_location_zone_known",
            "error",
            "Locations whose zone is not in dim_zone",
            f"SELECT COUNT(*) AS n FROM {t.dim_location} l LEFT JOIN {t.dim_zone} z ON z.zone = l.zone WHERE z.zone IS NULL",
        ),
        Assertion(
            "fct_unique_keys",
            "error",
            "Duplicate (zone, hour_utc) in gold.fct_zone_hour",
            _dup(f, "zone, hour_utc"),
        ),
        Assertion(
            "fct_no_hour_gaps",
            "error",
            "Zones where the hourly spine has gaps",
            f"SELECT COUNT(*) AS n FROM (SELECT zone FROM {f} GROUP BY zone "
            f"HAVING COUNT(*) <> CAST((unix_timestamp(MAX(hour_utc)) - unix_timestamp(MIN(hour_utc))) / 3600 AS INT) + 1)",
        ),
        Assertion(
            "fct_complete_local_days",
            "error",
            "Interior local days whose row count differs from 23, 24 or 25",
            f"WITH d AS (SELECT zone, date_local, COUNT(*) AS c, MAX(hours_in_local_day) AS h FROM {f} GROUP BY zone, date_local), "
            f"b AS (SELECT zone, MIN(date_local) AS mn, MAX(date_local) AS mx FROM {f} GROUP BY zone) "
            f"SELECT COUNT(*) AS n FROM d JOIN b ON b.zone = d.zone "
            f"WHERE d.c <> d.h AND d.date_local > b.mn AND d.date_local < b.mx",
        ),
        Assertion(
            "fct_forecast_no_lookahead",
            "error",
            "Forecast runs issued after the D-002 cutoff",
            f"SELECT COUNT(*) AS n FROM {f} WHERE fcst_issued_at IS NOT NULL AND fcst_issued_at > {cutoff}",
        ),
        Assertion(
            "fct_reservoir_no_lookahead",
            "error",
            "Reservoir weeks used before they were published",
            f"SELECT COUNT(*) AS n FROM {f} x JOIN {t.reservoir} r ON r.zone = x.zone AND r.week_start = x.reservoir_week_start "
            f"WHERE r.published_at > x.hour_utc",
        ),
        Assertion(
            "fct_generation_total_consistent",
            "error",
            "gen_total_mw differs from the sum of the groups",
            f"SELECT COUNT(*) AS n FROM {f} WHERE gen_total_mw IS NOT NULL AND ABS(gen_total_mw - ({group_sum})) > 0.001",
        ),
        Assertion(
            "fct_plausible_values",
            "error",
            "Values outside plausible ranges",
            f"SELECT COUNT(*) AS n FROM {f} WHERE price_eur_mwh_avg NOT BETWEEN -500 AND 4000 OR gen_total_mw < 0 "
            f"OR obs_temp_c NOT BETWEEN -50 AND 45 OR obs_wind_speed_ms NOT BETWEEN 0 AND 80 "
            f"OR reservoir_fill_pct NOT BETWEEN 0 AND 110",
        ),
        Assertion(
            "fct_no_internal_price_holes",
            "warn",
            "Hours without a price between the first and last loaded price",
            f"SELECT COUNT(*) AS n FROM {f} WHERE price_eur_mwh_avg IS NULL "
            f"AND hour_utc >= (SELECT MIN(interval_start) FROM {t.power_price}) "
            f"AND hour_utc <= (SELECT MAX(interval_start) FROM {t.power_price})",
        ),
        Assertion(
            "generation_complete_days_except_b10",
            "warn",
            "Interior local days where a non-B10 production type does not have a full set of quarter-hours (D-018)",
            f"WITH g AS (SELECT zone, production_type, to_date(from_utc_timestamp(interval_start, '{TZ}')) AS d, COUNT(*) AS c "
            f"FROM {t.power_generation} WHERE resolution = 'PT15M' AND production_type <> 'B10' GROUP BY 1, 2, 3), "
            f"b AS (SELECT zone, MIN(d) AS mn, MAX(d) AS mx FROM g GROUP BY zone) "
            f"SELECT COUNT(*) AS n FROM g JOIN b ON b.zone = g.zone "
            f"WHERE g.d > b.mn AND g.d < b.mx AND g.c <> 4 * {_hours_in_day('g.d')}",
        ),
    ]
