# ruff: noqa: E501
"""Spark tests for gold.fct_zone_hour (skipped without PySpark)."""

import os
import time
from datetime import datetime

import pytest

os.environ["TZ"] = "UTC"  # Python datetimes from collect() follow the process time zone
if hasattr(time, "tzset"):
    time.tzset()

pytest.importorskip("pyspark")
from pyspark.sql import SparkSession  # noqa: E402

from energy_platform.gold.fct_zone_hour import Tables, build_select_sql  # noqa: E402

T = Tables(
    power_price="v_price",
    power_generation="v_gen",
    met_observation="v_obs",
    met_forecast="v_fc",
    reservoir="v_res",
    dim_zone="v_zone",
    dim_location="v_loc",
)


@pytest.fixture(scope="module")
def sp():
    s = (
        SparkSession.builder.master("local[1]")
        .appName("fct-test")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.ui.enabled", "false")
        .config("spark.sql.shuffle.partitions", "1")
        .getOrCreate()
    )
    yield s
    s.stop()


def ts(s):
    return datetime.fromisoformat(s)


def view(sp, name, ddl, rows):
    sp.createDataFrame(rows, ddl).createOrReplaceTempView(name)


def setup_views(sp, price=(), gen=(), obs=(), fc=(), res=()):
    view(
        sp,
        "v_price",
        "zone string, interval_start timestamp, price_eur_mwh double",
        list(price),
    )
    view(
        sp,
        "v_gen",
        "zone string, interval_start timestamp, interval_end timestamp, "
        "production_type string, production_group string, generation_mw double",
        list(gen),
    )
    view(
        sp,
        "v_obs",
        "station_id string, observed_at timestamp, temp_c double, wind_speed_ms double, "
        "precip_1h_mm double, snow_depth_cm double",
        list(obs),
    )
    view(
        sp,
        "v_fc",
        "location_id string, issued_at timestamp, valid_at timestamp, temp_c double, "
        "wind_speed_ms double, precip_1h_mm double",
        list(fc),
    )
    view(
        sp,
        "v_res",
        "zone string, week_start date, fill_pct double, published_at timestamp",
        list(res),
    )
    view(sp, "v_zone", "zone string", [("NO2",)])
    view(
        sp,
        "v_loc",
        "location_id string, zone string, station_id string, weight double, is_active boolean",
        [
            ("a", "NO2", "SN1", 1.0, True),
            ("b", "NO2", "SN2", 3.0, True),
            ("c", "NO2", "SN3", 5.0, False),
        ],
    )


def run(sp, start, end):
    return {
        (r.zone, r.hour_utc): r
        for r in sp.sql(build_select_sql(ts(start), ts(end), ["NO2"], T)).collect()
    }


def quarters(h, ptype, group, mw, skip=()):
    out = []
    for i in range(4):
        if i in skip:
            continue
        a = ts(f"2026-06-10T{h:02d}:{i * 15:02d}:00")
        b = (
            ts(f"2026-06-10T{h:02d}:{i * 15 + 15:02d}:00")
            if i < 3
            else ts(f"2026-06-10T{h + 1:02d}:00:00")
        )
        out.append(("NO2", a, b, ptype, group, mw))
    return out


def test_spine_has_one_row_per_hour_even_when_empty(sp):
    setup_views(sp)
    rows = run(sp, "2026-06-10T00:00:00", "2026-06-10T06:00:00")
    assert len(rows) == 6
    r = rows[("NO2", ts("2026-06-10T03:00:00"))]
    assert (
        r.price_eur_mwh_avg is None
        and r.gen_total_mw is None
        and r.reservoir_fill_pct is None
    )


def test_clock_change_days_have_23_and_25_hours(sp):
    setup_views(sp)
    spring = run(
        sp, "2026-03-28T23:00:00", "2026-03-29T22:00:00"
    )  # whole Oslo day 29 Mar
    assert len(spring) == 23 and {r.hours_in_local_day for r in spring.values()} == {23}
    assert {r.date_local.isoformat() for r in spring.values()} == {"2026-03-29"}
    autumn = run(
        sp, "2026-10-24T22:00:00", "2026-10-25T23:00:00"
    )  # whole Oslo day 25 Oct
    assert len(autumn) == 25 and {r.hours_in_local_day for r in autumn.values()} == {25}
    first = autumn[("NO2", ts("2026-10-24T22:00:00"))]
    assert first.hour_local == ts("2026-10-25T00:00:00")


def test_price_hourly_and_quarterly(sp):
    price = [("NO2", ts("2026-06-10T01:00:00"), 50.0)]
    price += [
        ("NO2", ts(f"2026-06-10T02:{m:02d}:00"), v)
        for m, v in zip((0, 15, 30, 45), (10.0, 20.0, 30.0, 40.0), strict=True)
    ]
    setup_views(sp, price=price)
    rows = run(sp, "2026-06-10T00:00:00", "2026-06-10T04:00:00")
    one, four = (
        rows[("NO2", ts("2026-06-10T01:00:00"))],
        rows[("NO2", ts("2026-06-10T02:00:00"))],
    )
    assert (one.price_eur_mwh_avg, one.price_interval_count) == (50.0, 1)
    assert (
        four.price_eur_mwh_avg,
        four.price_eur_mwh_min,
        four.price_eur_mwh_max,
        four.price_interval_count,
    ) == (25.0, 10.0, 40.0, 4)


def test_generation_hourly_mean_and_pumped_storage_zero(sp):
    gen = quarters(0, "B12", "hydro", 100.0) + quarters(0, "B19", "wind", 20.0)
    gen += quarters(1, "B12", "hydro", 200.0) + quarters(1, "B19", "wind", 40.0)
    gen += quarters(
        1, "B10", "hydro", 80.0, skip=(0, 1, 2)
    )  # B10 only 1 quarter -> 20 MW mean
    setup_views(sp, gen=gen)
    rows = run(sp, "2026-06-10T00:00:00", "2026-06-10T03:00:00")
    h0, h1 = (
        rows[("NO2", ts("2026-06-10T00:00:00"))],
        rows[("NO2", ts("2026-06-10T01:00:00"))],
    )
    assert (h0.gen_hydro_mw, h0.gen_wind_mw, h0.gen_total_mw) == (
        100.0,
        20.0,
        120.0,
    )  # no B10 at all: 0 MW
    assert h0.gen_solar_mw == 0.0
    assert h1.gen_hydro_mw == pytest.approx(220.0) and h1.gen_total_mw == pytest.approx(
        260.0
    )


def test_incomplete_non_pumped_type_nulls_generation(sp):
    gen = quarters(0, "B12", "hydro", 100.0) + quarters(
        0, "B19", "wind", 20.0, skip=(2,)
    )
    gen += quarters(1, "B12", "hydro", 100.0) + quarters(1, "B19", "wind", 20.0)
    setup_views(sp, gen=gen)
    rows = run(sp, "2026-06-10T00:00:00", "2026-06-10T03:00:00")
    assert rows[("NO2", ts("2026-06-10T00:00:00"))].gen_total_mw is None
    assert rows[("NO2", ts("2026-06-10T01:00:00"))].gen_total_mw == 120.0
    assert (
        rows[("NO2", ts("2026-06-10T02:00:00"))].gen_total_mw is None
    )  # nothing reported at all


def test_observations_weighted_active_only_and_null_aware(sp):
    t = ts("2026-06-10T05:00:00")
    obs = [
        ("SN1", t, 10.0, 4.0, None, None),
        ("SN2", t, 20.0, None, None, 6.0),
        ("SN3", t, 99.0, 99.0, 99.0, 99.0),
    ]  # inactive location is ignored
    setup_views(sp, obs=obs)
    r = run(sp, "2026-06-10T04:00:00", "2026-06-10T07:00:00")[("NO2", t)]
    assert r.obs_temp_c == pytest.approx((1 * 10 + 3 * 20) / 4)
    assert r.obs_wind_speed_ms == pytest.approx(4.0)  # only SN1 reports wind
    assert r.obs_precip_mm is None
    assert r.obs_snow_depth_cm == pytest.approx(6.0)  # only SN2 reports snow


def test_forecast_uses_latest_run_before_cutoff(sp):
    # Delivery day 2026-06-10 (Oslo, UTC+2): cutoff = 2026-06-09 10:00 Oslo = 08:00Z.
    v = ts("2026-06-10T12:00:00")
    fc = [
        ("a", ts("2026-06-09T05:00:00"), v, 10.0, 1.0, 0.0),
        (
            "a",
            ts("2026-06-09T08:00:00"),
            v,
            12.0,
            2.0,
            0.0,
        ),  # latest allowed (== cutoff)
        (
            "a",
            ts("2026-06-09T09:00:00"),
            v,
            99.0,
            99.0,
            9.0,
        ),  # after cutoff: must not be used
        ("b", ts("2026-06-09T06:00:00"), v, 20.0, 4.0, 1.0),
    ]
    setup_views(sp, fc=fc)
    r = run(sp, "2026-06-10T10:00:00", "2026-06-10T14:00:00")[("NO2", v)]
    assert r.fcst_temp_c == pytest.approx((1 * 12 + 3 * 20) / 4)
    assert r.fcst_wind_speed_ms == pytest.approx((1 * 2 + 3 * 4) / 4)
    assert r.fcst_issued_at == ts("2026-06-09T08:00:00")


def test_forecast_missing_when_only_late_runs_exist(sp):
    v = ts("2026-06-10T12:00:00")
    setup_views(sp, fc=[("a", ts("2026-06-09T09:00:00"), v, 5.0, 1.0, 0.0)])
    assert (
        run(sp, "2026-06-10T10:00:00", "2026-06-10T14:00:00")[("NO2", v)].fcst_temp_c
        is None
    )


def test_reservoir_as_of_published_at(sp):
    res = [
        ("NO2", datetime(2026, 12, 7).date(), 50.0, ts("2026-12-16T11:00:00")),
        ("NO2", datetime(2026, 12, 14).date(), 48.0, ts("2026-12-23T11:00:00")),
    ]
    setup_views(sp, res=res)
    rows = run(sp, "2026-12-16T10:00:00", "2026-12-23T13:00:00")
    assert (
        rows[("NO2", ts("2026-12-16T10:00:00"))].reservoir_fill_pct is None
    )  # not public yet
    assert rows[("NO2", ts("2026-12-16T11:00:00"))].reservoir_fill_pct == 50.0
    assert rows[("NO2", ts("2026-12-23T10:00:00"))].reservoir_fill_pct == 50.0
    last = rows[("NO2", ts("2026-12-23T11:00:00"))]
    assert (last.reservoir_fill_pct, last.reservoir_week_start.isoformat()) == (
        48.0,
        "2026-12-14",
    )
