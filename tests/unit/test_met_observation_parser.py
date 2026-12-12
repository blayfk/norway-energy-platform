import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from energy_platform.silver.met_observation import parse_observations

FIXTURES = Path(__file__).parents[1] / "fixtures" / "frost"


def _obs(element, value, unit, quality=0):
    return {
        "elementId": element,
        "value": value,
        "unit": unit,
        "level": {"levelType": "height_above_ground", "value": 2, "unit": "m"},
        "timeOffset": "PT0H",
        "timeResolution": "PT1H",
        "timeSeriesId": 0,
        "qualityCode": quality,
    }


def _doc(items):
    return json.dumps({"@type": "ObservationResponse", "data": items})


def _item(hour, observations, source="SN47300:0"):
    return {
        "sourceId": source,
        "referenceTime": f"2026-12-01T{hour:02d}:00:00.000Z",
        "observations": observations,
    }


FULL = [
    _obs("air_temperature", 6.4, "degC"),
    _obs("wind_speed", 11.2, "m/s"),
    _obs("wind_from_direction", 240, "degrees"),
    _obs("relative_humidity", 88, "percent"),
    _obs("air_pressure_at_sea_level", 1004.3, "hPa"),
    _obs("sum(precipitation_amount PT1H)", 0.6, "mm"),
]


def test_elements_become_columns_of_one_row_per_station_and_hour():
    rows = parse_observations(_doc([_item(0, FULL), _item(1, FULL)]))
    assert len(rows) == 2
    first = rows[0]
    assert first["station_id"] == "SN47300"
    assert first["observed_at"] == datetime(2026, 12, 1, 0, tzinfo=timezone.utc)
    assert first["temp_c"] == 6.4
    assert first["wind_speed_ms"] == 11.2
    assert first["wind_from_deg"] == 240
    assert first["humidity_pct"] == 88
    assert first["pressure_hpa"] == 1004.3
    assert first["precip_1h_mm"] == 0.6
    assert first["snow_depth_cm"] is None
    assert first["quality_code"] == 0


def test_snow_depth_is_read_when_the_station_reports_it():
    rows = parse_observations(_doc([_item(6, FULL + [_obs("surface_snow_thickness", 12, "cm")],
                                          source="SN40880:0")]))
    assert rows[0]["station_id"] == "SN40880"
    assert rows[0]["snow_depth_cm"] == 12


def test_frost_no_snow_code_becomes_zero_depth():
    rows = parse_observations(
        _doc([_item(6, [_obs("surface_snow_thickness", -1, "cm")], source="SN40880:0")])
    )
    assert rows[0]["snow_depth_cm"] == 0.0


def test_other_negative_snow_depths_are_errors():
    with pytest.raises(ValueError, match="negative snow"):
        parse_observations(_doc([_item(6, [_obs("surface_snow_thickness", -2, "cm")])]))


def test_negative_temperatures_are_left_alone():
    rows = parse_observations(_doc([_item(0, [_obs("air_temperature", -5.5, "degC")])]))
    assert rows[0]["temp_c"] == -5.5


def test_missing_elements_stay_none():
    rows = parse_observations(_doc([_item(0, [_obs("air_temperature", 3.0, "degC")])]))
    assert rows[0]["temp_c"] == 3.0
    assert rows[0]["wind_speed_ms"] is None
    assert rows[0]["precip_1h_mm"] is None


def test_unknown_elements_are_ignored():
    rows = parse_observations(_doc([_item(0, FULL + [_obs("dew_point_temperature", 4.0, "degC")])]))
    assert len(rows) == 1
    assert "dew_point_temperature" not in rows[0]


def test_best_quality_reading_wins_when_an_element_appears_twice():
    both = [_obs("air_temperature", 9.9, "degC", quality=3), _obs("air_temperature", 6.4, "degC", 0)]
    rows = parse_observations(_doc([_item(0, both)]))
    assert rows[0]["temp_c"] == 6.4


def test_row_quality_is_the_worst_code_among_its_elements():
    mixed = [_obs("air_temperature", 6.4, "degC", 0), _obs("wind_speed", 11.2, "m/s", 2)]
    assert parse_observations(_doc([_item(0, mixed)]))[0]["quality_code"] == 2


def test_unexpected_unit_is_an_error_not_a_silent_conversion():
    with pytest.raises(ValueError, match="unit"):
        parse_observations(_doc([_item(0, [_obs("surface_snow_thickness", 0.12, "m")])]))


def test_not_an_observation_document_is_rejected():
    with pytest.raises(ValueError):
        parse_observations('{"hello": 1}')


@pytest.mark.skipif(not (FIXTURES / "observations_utsira_2026-12-01.json").exists(),
                    reason="no real Frost fixture saved")
def test_real_utsira_fixture():
    rows = parse_observations((FIXTURES / "observations_utsira_2026-12-01.json").read_bytes())
    assert len(rows) >= 20
    hours = [r["observed_at"] for r in rows]
    assert hours == sorted(hours) and len(set(hours)) == len(hours)
    assert {r["station_id"] for r in rows} == {"SN47300"}
    assert all(r["snow_depth_cm"] is None for r in rows)  # Utsira reports no snow depth
    assert all(-50 < r["temp_c"] < 50 for r in rows if r["temp_c"] is not None)
    assert all(r["wind_speed_ms"] >= 0 for r in rows if r["wind_speed_ms"] is not None)
    assert all(0 <= r["humidity_pct"] <= 100 for r in rows if r["humidity_pct"] is not None)
    assert all(900 < r["pressure_hpa"] < 1100 for r in rows if r["pressure_hpa"] is not None)
    assert all(r["precip_1h_mm"] >= 0 for r in rows if r["precip_1h_mm"] is not None)


@pytest.mark.skipif(not (FIXTURES / "observations_hovden_2026-12-01.json").exists(),
                    reason="no real Frost fixture saved")
def test_real_hovden_fixture():
    rows = parse_observations((FIXTURES / "observations_hovden_2026-12-01.json").read_bytes())
    assert len(rows) >= 20
    assert {r["station_id"] for r in rows} == {"SN40880"}
    # On 1 December Frost reported "no snow" (-1) for every hour; we store that as 0 cm
    assert {r["snow_depth_cm"] for r in rows} == {0.0}
