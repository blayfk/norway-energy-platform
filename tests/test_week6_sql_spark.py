"""Run the week 6 SQL (forecast-error view and dashboard datasets) against temp views in local Spark."""

import os
import re
import time
from datetime import datetime
from pathlib import Path

import pytest

os.environ["TZ"] = "UTC"
if hasattr(time, "tzset"):
    time.tzset()

pytest.importorskip("pyspark")
from pyspark.sql import SparkSession

SQL = Path(__file__).resolve().parents[1] / "sql"


def local(sql: str) -> str:
    """Point energy.<schema>.<table> at temp views named <table>."""
    return re.sub(r"energy\.(?:gold|silver|ops)\.(\w+)", r"\1", sql)


def select_of(view_sql: str) -> str:
    return re.sub(r"(?is)^.*?create or replace view \S+ as\s*", "", view_sql).strip().rstrip(";")


def ts(s):
    return datetime.fromisoformat(s)


@pytest.fixture(scope="module")
def sp():
    s = (
        SparkSession.builder.master("local[1]")
        .appName("w6-sql")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.ui.enabled", "false")
        .config("spark.sql.shuffle.partitions", "1")
        .getOrCreate()
    )
    yield s
    s.stop()


def view(sp, name, ddl, rows):
    sp.createDataFrame(rows, ddl).createOrReplaceTempView(name)


def test_forecast_error_view_and_lead_buckets(sp):
    view(
        sp,
        "met_forecast_hourly",
        "location_id string, issued_at timestamp, valid_at timestamp, lead_hours int, temp_c double, wind_speed_ms double, precip_1h_mm double",
        [
            ("a", ts("2026-12-20T00:00:00"), ts("2026-12-20T03:00:00"), 3, 5.0, 8.0, 0.0),
            ("a", ts("2026-12-19T00:00:00"), ts("2026-12-20T03:00:00"), 27, 7.0, 6.0, 1.0),
            ("b", ts("2026-12-20T00:00:00"), ts("2026-12-20T03:00:00"), 3, 1.0, 2.0, 0.0),
        ],
    )
    view(
        sp,
        "met_observation_hourly",
        "station_id string, observed_at timestamp, temp_c double, wind_speed_ms double, precip_1h_mm double",
        [("SN1", ts("2026-12-20T03:00:00"), 4.0, 9.0, 0.0)],
    )
    view(
        sp,
        "dim_location",
        "location_id string, zone string, station_id string, is_active boolean",
        [("a", "NO2", "SN1", True), ("b", "NO2", None, True)],
    )
    view_sql = (SQL / "setup/31_gold_forecast_error_view.sql").read_text()
    sp.sql(local(select_of(view_sql))).createOrReplaceTempView("v_forecast_error")
    rows = {r.lead_hours: r for r in sp.sql("SELECT * FROM v_forecast_error").collect()}
    assert set(rows) == {3, 27}  # location b has no station, so it is excluded
    assert rows[3].temp_error_c == pytest.approx(1.0) and rows[27].wind_error_ms == pytest.approx(
        -3.0
    )
    out = {
        r.lead_bucket: r
        for r in sp.sql(
            local(
                (SQL / "dashboards/d7_forecast_error_by_lead.sql").read_text().rstrip().rstrip(";")
            )
        ).collect()
    }
    assert set(out) == {"0-5 h", "24-47 h"} and out["0-5 h"].temp_mae_c == pytest.approx(1.0)


def dataset(sp):
    def run(name):
        return sp.sql(local((SQL / "dashboards" / name).read_text().rstrip().rstrip(";"))).collect()

    return run


def fct_rows():
    rows = []
    for d, price in (("2026-12-01", 50.0), ("2026-12-02", 70.0)):
        for h in range(24):
            hour_local = ts(f"{d}T{h:02d}:00:00")
            rows.append(
                (
                    "NO2",
                    hour_local,
                    datetime.fromisoformat(d).date(),
                    24,
                    price,
                    price,
                    price,
                    10.0,
                    20.0,
                    5.0,
                    100.0,
                    datetime.fromisoformat("2026-11-30").date(),
                    60.0,
                )
            )
    return rows


def test_dashboard_datasets_run_and_return_expected_shapes(sp):
    view(
        sp,
        "fct_zone_hour",
        "zone string, hour_local timestamp, date_local date, hours_in_local_day int, price_eur_mwh_avg double, "
        "price_eur_mwh_min double, price_eur_mwh_max double, gen_wind_mw double, gen_hydro_mw double, gen_total_mw double, "
        "gen_other_mw double, reservoir_week_start date, reservoir_fill_pct double",
        fct_rows(),
    )
    q = dataset(sp)
    daily = q("d1_price_daily.sql")
    assert [(r.date_local.isoformat(), r.avg_price) for r in daily] == [
        ("2026-12-01", 50.0),
        ("2026-12-02", 70.0),
    ]
    assert len(q("d2_price_vs_wind_hydro.sql")) == 2  # both days are complete
    profile = q("d3_hourly_profile.sql")
    assert {r.day_type for r in profile} == {"Weekday"}  # 1-2 Dec 2026 are Tuesday and Wednesday
    assert len(profile) == 24
    res = q("d4_reservoir_vs_price.sql")
    assert len(res) == 1 and res[0].avg_price == pytest.approx(60.0)


def test_model_and_health_datasets(sp):
    view(
        sp,
        "v_model_metric_latest",
        "scope string, zone string, model string, n_hours long, mae double, rmse double, bias double, mae_vs_baseline_pct double, data_through date",
        [
            (
                "all_days",
                "NO2",
                "naive_d1",
                100,
                10.0,
                12.0,
                0.0,
                0.0,
                datetime(2026, 12, 24).date(),
            ),
            (
                "all_days",
                "NO2",
                "ridge_cal",
                100,
                6.0,
                8.0,
                0.1,
                -40.0,
                datetime(2026, 12, 24).date(),
            ),
            (
                "forecast_days",
                "NO2",
                "naive_d1",
                20,
                9.0,
                11.0,
                0.0,
                0.0,
                datetime(2026, 12, 24).date(),
            ),
            (
                "forecast_days",
                "NO2",
                "naive_w1",
                20,
                1.0,
                1.0,
                0.0,
                -90.0,
                datetime(2026, 12, 24).date(),
            ),
        ],
    )
    view(
        sp,
        "model_prediction",
        "zone string, model string, hour_utc timestamp, date_local date, y_true double, y_pred double",
        [
            ("NO2", m, ts("2026-12-24T10:00:00"), datetime(2026, 12, 24).date(), 50.0, p)
            for m, p in (("naive_d1", 55.0), ("ridge_cal", 51.0), ("naive_w1", 70.0))
        ],
    )
    view(
        sp,
        "v_freshness_latest",
        "dataset string, status string, detail string",
        [("prices", "OK", "fine")],
    )
    view(
        sp,
        "v_dq_latest",
        "assertion string, status string, violations long",
        [("fct_unique_keys", "OK", 0)],
    )
    q = dataset(sp)
    board = q("d5_model_leaderboard.sql")
    assert [(r.scope, r.model) for r in board] == [
        ("all_days", "ridge_cal"),
        ("all_days", "naive_d1"),
        ("forecast_days", "naive_w1"),
        ("forecast_days", "naive_d1"),
    ]
    series = {r.series: r.price for r in q("d6_predicted_vs_actual.sql")}
    assert series == {
        "actual": 50.0,
        "ridge_cal": 51.0,
        "naive_d1": 55.0,
    }  # best model plus baseline, not naive_w1
    health = q("d8_pipeline_health.sql")
    assert {(r.kind, r.name) for r in health} == {
        ("freshness", "prices"),
        ("quality", "fct_unique_keys"),
    }
