from datetime import datetime, timezone

import pytest

from energy_platform.ops.freshness import (
    FAIL,
    OK,
    RULES,
    WARN,
    OpsTables,
    Rule,
    build_latest_sql,
    evaluate,
    evaluate_rows,
    worst,
)

LAG = Rule("x", "met_observation", "observed_at", "lag", False, 12, 36)
PRICE = next(r for r in RULES if r.dataset == "prices")


def epoch(s):
    return datetime.fromisoformat(s).replace(tzinfo=timezone.utc).timestamp()


def test_lag_thresholds():
    now = datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc)
    assert evaluate(LAG, None, epoch("2026-12-23T10:00:00"), now).status == OK
    assert evaluate(LAG, None, epoch("2026-12-22T20:00:00"), now).status == WARN  # 16 h
    assert evaluate(LAG, None, epoch("2026-12-21T12:00:00"), now).status == FAIL  # 48 h
    assert evaluate(LAG, None, None, now).status == FAIL


def test_requires_aware_now():
    with pytest.raises(ValueError):
        evaluate(LAG, None, 0, datetime(2026, 1, 1))


def test_prices_before_and_after_tomorrow_cutoff():
    # 23 Dec 2026, Oslo is UTC+1. End of 23 Dec local = 2026-12-23T23:00Z, end of 24 Dec = 2026-12-24T23:00Z.
    morning = datetime(2026, 12, 23, 9, 0, tzinfo=timezone.utc)  # 10:00 Oslo
    evening = datetime(2026, 12, 23, 16, 0, tzinfo=timezone.utc)  # 17:00 Oslo
    today_only = epoch("2026-12-23T23:00:00")
    with_tomorrow = epoch("2026-12-24T23:00:00")
    assert evaluate(PRICE, "NO2", today_only, morning).status == OK
    assert evaluate(PRICE, "NO2", today_only, evening).status == WARN
    assert evaluate(PRICE, "NO2", with_tomorrow, evening).status == OK
    assert evaluate(PRICE, "NO2", epoch("2026-12-22T23:00:00"), morning).status == FAIL


def test_prices_horizon_across_clock_change():
    # 29 Mar 2026 has 23 hours. Oslo is UTC+1 until 02:00, then UTC+2; local day ends 2026-03-29T22:00Z.
    now = datetime(2026, 3, 29, 9, 0, tzinfo=timezone.utc)
    assert evaluate(PRICE, "NO2", epoch("2026-03-29T22:00:00"), now).status == OK
    assert evaluate(PRICE, "NO2", epoch("2026-03-29T21:00:00"), now).status == FAIL


def test_missing_zone_is_fail_and_worst():
    now = datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc)
    rule = Rule("g", "power_generation", "interval_end", "lag", True, 12, 36)
    res = evaluate_rows(rule, [("NO2", epoch("2026-12-23T11:00:00"))], ["NO2", "NO1"], now)
    assert [(r.zone, r.status) for r in res] == [("NO2", OK), ("NO1", FAIL)]
    assert worst(res) == FAIL and worst([res[0]]) == OK


def test_sql_builder_and_zone_validation():
    t = OpsTables()
    sql = build_latest_sql(next(r for r in RULES if r.dataset == "generation"), t, ["NO2"])
    assert (
        "energy.silver.power_generation" in sql
        and "zone IN ('NO2')" in sql
        and "unix_timestamp(MAX(interval_end))" in sql
    )
    assert "GROUP BY" not in build_latest_sql(LAG, t, ["NO2"])
    with pytest.raises(ValueError):
        build_latest_sql(LAG, t, ["NO2'; --"])


def test_every_rule_points_at_a_table():
    t = OpsTables()
    for r in RULES:
        assert getattr(t, r.table_attr).startswith("energy.")
