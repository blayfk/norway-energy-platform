import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from energy_platform.silver.met_forecast import parse_forecast

REAL_FIXTURE = Path(__file__).parents[1] / "fixtures" / "met" / "locationforecast_utsira.json"


def _doc():
    def step(time, temp, wind, with_hour=True):
        data = {
            "instant": {
                "details": {
                    "air_pressure_at_sea_level": 1002.1,
                    "air_temperature": temp,
                    "cloud_area_fraction": 80.0,
                    "relative_humidity": 90.5,
                    "wind_from_direction": 230.0,
                    "wind_speed": wind,
                }
            },
            "next_6_hours": {"summary": {"symbol_code": "cloudy"}},
        }
        if with_hour:
            data["next_1_hours"] = {
                "summary": {"symbol_code": "lightrain"},
                "details": {"precipitation_amount": 0.4},
            }
        return {"time": time, "data": data}

    return {
        "type": "Feature",
        "geometry": {"type": "Point", "coordinates": [4.8723, 59.3065, 55]},
        "properties": {
            "meta": {"updated_at": "2026-12-12T14:30:45Z"},
            "timeseries": [
                step("2026-12-12T14:00:00Z", 6.1, 9.0),
                step("2026-12-12T15:00:00Z", 6.0, 9.4),
                step("2026-12-12T16:00:00Z", 5.8, 10.2),
                step("2026-12-14T00:00:00Z", 4.2, 7.7, with_hour=False),
            ],
        },
    }


def test_rows_carry_issue_time_valid_time_and_values():
    rows = parse_forecast(json.dumps(_doc()), "no2_utsira")
    assert len(rows) == 4
    first = rows[0]
    assert first["location_id"] == "no2_utsira"
    assert first["issued_at"] == datetime(2026, 12, 12, 14, 30, 45, tzinfo=timezone.utc)
    assert first["valid_at"] == datetime(2026, 12, 12, 14, tzinfo=timezone.utc)
    assert first["temp_c"] == 6.1
    assert first["wind_speed_ms"] == 9.0
    assert first["precip_1h_mm"] == 0.4
    assert first["symbol_code"] == "lightrain"


def test_lead_hours_count_from_the_hour_of_issue():
    rows = parse_forecast(json.dumps(_doc()), "no2_utsira")
    assert [r["lead_hours"] for r in rows] == [0, 1, 2, 34]


def test_later_steps_without_an_hourly_block_have_null_precipitation():
    rows = parse_forecast(json.dumps(_doc()), "no2_utsira")
    assert rows[-1]["precip_1h_mm"] is None
    assert rows[-1]["symbol_code"] is None


def test_not_a_forecast_document_is_rejected():
    with pytest.raises(ValueError):
        parse_forecast('{"hello": 1}', "no2_utsira")
    with pytest.raises(ValueError):
        parse_forecast("not json", "no2_utsira")


@pytest.mark.skipif(not REAL_FIXTURE.exists(), reason="no real MET fixture saved yet")
def test_real_fixture_parses_and_looks_sane():
    rows = parse_forecast(REAL_FIXTURE.read_bytes(), "no2_utsira")
    assert len(rows) > 40
    valid = [r["valid_at"] for r in rows]
    assert valid == sorted(valid) and len(set(valid)) == len(valid)
    assert rows[0]["lead_hours"] in (0, 1)
    assert all(-50 < r["temp_c"] < 50 for r in rows)
    assert all(r["wind_speed_ms"] >= 0 for r in rows)
