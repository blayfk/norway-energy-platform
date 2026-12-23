from datetime import datetime

import pytest

from energy_platform.gold.fct_zone_hour import build_merge_sql, build_select_sql


def test_rejects_bad_inputs():
    a, b = datetime(2026, 1, 1), datetime(2026, 1, 2)
    with pytest.raises(ValueError):
        build_select_sql(b, a, ["NO2"])
    with pytest.raises(ValueError):
        build_select_sql(a, b, [])
    with pytest.raises(ValueError):
        build_select_sql(a, b, ["NO2'; DROP"])
    with pytest.raises(ValueError):
        build_select_sql(datetime(2026, 1, 1, 0, 30), b, ["NO2"])


def test_merge_sql_keys_and_columns():
    sql = build_merge_sql("energy.gold.fct_zone_hour", "v", ["zone", "hour_utc", "x"])
    assert "t.zone = s.zone AND t.hour_utc = s.hour_utc" in sql
    assert "t.x = s.x" in sql and "t.zone = s.zone," not in sql
