import itertools
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from energy_platform.silver.power_price import parse_hvakosterstrommen
from energy_platform.utils.time import OSLO, local_day_window_utc

FIXTURE = Path(__file__).parents[1] / "fixtures" / "hvakosterstrommen" / "NO2_2026-12-01.json"


def _payload_for_local_day(day, step_minutes):
    start, end = local_day_window_utc(day)
    items, t = [], start
    while t < end:
        nxt = t + timedelta(minutes=step_minutes)
        items.append(
            {
                "NOK_per_kWh": 1.0,
                "EUR_per_kWh": 0.1,
                "EXR": 10.0,
                "time_start": t.astimezone(OSLO).isoformat(),
                "time_end": nxt.astimezone(OSLO).isoformat(),
            }
        )
        t = nxt
    return json.dumps(items)


def test_parses_the_real_fixture():
    rows = parse_hvakosterstrommen(FIXTURE.read_bytes(), "NO2")
    assert len(rows) == 24
    first = rows[0]
    assert first["zone"] == "NO2"
    assert first["interval_start"] == datetime(2026, 11, 30, 23, tzinfo=timezone.utc)
    assert first["interval_end"] == datetime(2026, 12, 1, 0, tzinfo=timezone.utc)
    assert first["resolution"] == "PT60M"
    assert first["price_eur_mwh"] == pytest.approx(176.88)


def test_intervals_are_contiguous_and_unique():
    rows = parse_hvakosterstrommen(FIXTURE.read_bytes(), "NO2")
    keys = {(r["zone"], r["interval_start"], r["resolution"]) for r in rows}
    assert len(keys) == len(rows)
    for prev, cur in itertools.pairwise(rows):
        assert cur["interval_start"] == prev["interval_end"]


@pytest.mark.parametrize(
    "day,expected", [(date(2026, 12, 1), 24), (date(2026, 3, 29), 23), (date(2026, 10, 25), 25)]
)
def test_clock_change_days_keep_every_interval(day, expected):
    rows = parse_hvakosterstrommen(_payload_for_local_day(day, 60), "NO2")
    assert len(rows) == expected
    assert len({r["interval_start"] for r in rows}) == expected
    for prev, cur in itertools.pairwise(rows):
        assert cur["interval_start"] == prev["interval_end"]


def test_fifteen_minute_data_gets_its_own_resolution():
    rows = parse_hvakosterstrommen(_payload_for_local_day(date(2026, 12, 1), 15), "NO2")
    assert len(rows) == 96
    assert {r["resolution"] for r in rows} == {"PT15M"}


def test_unsupported_interval_is_rejected():
    with pytest.raises(ValueError):
        parse_hvakosterstrommen(_payload_for_local_day(date(2026, 12, 1), 30), "NO2")


def test_missing_field_is_rejected():
    bad = json.dumps(
        [{"time_start": "2026-12-01T00:00:00+01:00", "time_end": "2026-12-01T01:00:00+01:00"}]
    )
    with pytest.raises(ValueError):
        parse_hvakosterstrommen(bad, "NO2")
