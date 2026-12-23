"""Spark tests for the quality assertions (skipped without PySpark)."""

import os
import time
from datetime import datetime, timedelta

import pytest

os.environ["TZ"] = "UTC"
if hasattr(time, "tzset"):
    time.tzset()

pytest.importorskip("pyspark")
from pyspark.sql import SparkSession

from energy_platform.ops.freshness import OpsTables
from energy_platform.ops.quality import build_assertions

T = OpsTables(
    power_price="q_price",
    power_generation="q_gen",
    met_observation="q_obs",
    met_forecast="q_fc",
    reservoir="q_res",
    dim_zone="q_zone",
    dim_location="q_loc",
    fct_zone_hour="q_fct",
)

FCT_DDL = (
    "zone string, hour_utc timestamp, date_local date, hours_in_local_day int, price_eur_mwh_avg double, "
    "gen_hydro_mw double, gen_wind_mw double, gen_thermal_mw double, gen_solar_mw double, gen_other_mw double, "
    "gen_total_mw double, obs_temp_c double, obs_wind_speed_ms double, fcst_issued_at timestamp, "
    "reservoir_fill_pct double, reservoir_week_start date"
)


@pytest.fixture(scope="module")
def sp():
    s = (
        SparkSession.builder.master("local[1]")
        .appName("q-test")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.ui.enabled", "false")
        .config("spark.sql.shuffle.partitions", "1")
        .getOrCreate()
    )
    yield s
    s.stop()


def ts(s):
    return datetime.fromisoformat(s)


def d(s):
    return datetime.fromisoformat(s).date()


def load(sp, price=(), gen=(), obs=(), fc=(), res=(), loc=None, fct=()):
    def v(name, ddl, rows):
        sp.createDataFrame(list(rows), ddl).createOrReplaceTempView(name)

    v("q_price", "zone string, interval_start timestamp, resolution string", price)
    v(
        "q_gen",
        "zone string, interval_start timestamp, resolution string, production_type string",
        gen,
    )
    v("q_obs", "station_id string, observed_at timestamp", obs)
    v("q_fc", "location_id string, issued_at timestamp, valid_at timestamp", fc)
    v("q_res", "zone string, week_start date, published_at timestamp", res)
    v("q_zone", "zone string", [("NO2",)])
    v(
        "q_loc",
        "location_id string, zone string, weight double",
        loc if loc is not None else [("a", "NO2", 1.0)],
    )
    v("q_fct", FCT_DDL, fct)


def run_all(sp):
    return {a.name: sp.sql(a.sql).first().n for a in build_assertions(T)}


def hour_row(h, **kw):
    base = {
        "zone": "NO2",
        "hour_utc": ts(f"2026-06-10T{h:02d}:00:00"),
        "date_local": d("2026-06-10"),
        "hours_in_local_day": 24,
        "price_eur_mwh_avg": 50.0,
        "gen_hydro_mw": 1.0,
        "gen_wind_mw": 1.0,
        "gen_thermal_mw": 0.0,
        "gen_solar_mw": 0.0,
        "gen_other_mw": 0.0,
        "gen_total_mw": 2.0,
        "obs_temp_c": 10.0,
        "obs_wind_speed_ms": 3.0,
        "fcst_issued_at": None,
        "reservoir_fill_pct": 50.0,
        "reservoir_week_start": None,
    }
    base.update(kw)
    return tuple(base[c.split()[0]] for c in FCT_DDL.split(", "))


def test_all_assertions_parse_and_pass_on_empty_tables(sp):
    load(sp)
    results = run_all(sp)
    assert len(results) == len(build_assertions(T)) and set(results.values()) == {0}


def test_clean_fact_rows_pass(sp):
    load(sp, fct=[hour_row(h) for h in range(3)])
    assert run_all(sp)["fct_unique_keys"] == 0 and run_all(sp)["fct_no_hour_gaps"] == 0


def test_silver_and_dimension_violations(sp):
    load(
        sp,
        price=[("NO2", ts("2026-06-10T00:00:00"), "PT60M")] * 2,
        loc=[("a", "NO2", 0.0), ("b", "NO9", 1.0)],
    )
    r = run_all(sp)
    assert r["silver_price_unique_keys"] == 1
    assert r["dim_location_weight_positive"] == 1
    assert r["dim_location_zone_known"] == 1


def test_fact_violations(sp):
    # hours 0, 1 and 3 (gap at 2); a duplicate of hour 0; forecast issued after cutoff; implausible price
    cut_bad = ts(
        "2026-06-09T09:00:00"
    )  # cutoff for 10 Jun is 2026-06-09 08:00Z (10:00 Oslo, UTC+2)
    rows = [
        hour_row(0),
        hour_row(0),
        hour_row(1, fcst_issued_at=cut_bad),
        hour_row(3, price_eur_mwh_avg=9999.0),
    ]
    load(sp, fct=rows)
    r = run_all(sp)
    assert r["fct_unique_keys"] == 1
    assert r["fct_forecast_no_lookahead"] == 1
    assert r["fct_plausible_values"] == 1


def test_hour_gap_detected(sp):
    load(sp, fct=[hour_row(0), hour_row(1), hour_row(3)])
    assert run_all(sp)["fct_no_hour_gaps"] == 1


def test_generation_total_and_reservoir_lookahead(sp):
    res = [("NO2", d("2026-06-08"), ts("2026-06-10T15:00:00"))]
    rows = [hour_row(0, gen_total_mw=5.0), hour_row(1, reservoir_week_start=d("2026-06-08"))]
    load(sp, res=res, fct=rows)
    r = run_all(sp)
    assert r["fct_generation_total_consistent"] == 1
    assert r["fct_reservoir_no_lookahead"] == 1  # hour 01:00 is before published_at 15:00


def test_warn_assertions(sp):
    # internal price hole: price known at hour 0 and 2, hour 1 has none
    price = [
        ("NO2", ts("2026-06-10T00:00:00"), "PT60M"),
        ("NO2", ts("2026-06-10T02:00:00"), "PT60M"),
    ]
    rows = [hour_row(0), hour_row(1, price_eur_mwh_avg=None), hour_row(2)]
    # generation: interior day 11 Jun has 95 quarters for B12 (one missing); B10 is ignored
    gen = []
    base = ts("2026-06-09T22:00:00")  # local midnight of 10 June in Oslo (UTC+2)
    for day_index in range(3):
        n = 95 if day_index == 1 else 96  # local 11 June is the interior day with a missing quarter
        for i in range(n):
            gen.append(("NO2", base + timedelta(days=day_index, minutes=15 * i), "PT15M", "B12"))
    gen.append(("NO2", ts("2026-06-11T05:00:00"), "PT15M", "B10"))
    load(sp, price=price, fct=rows, gen=gen)
    r = run_all(sp)
    assert r["fct_no_internal_price_holes"] == 1
    assert r["generation_complete_days_except_b10"] == 1
