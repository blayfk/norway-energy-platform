from datetime import datetime, timezone
from pathlib import Path

import pytest

from energy_platform.silver.generation import load_production_types, parse_generation
from tests.helpers import ACK_NO_DATA, generation_xml

ROOT = Path(__file__).parents[2]
TYPES = load_production_types(ROOT / "config" / "production_types.csv")
REAL = ROOT / "tests" / "fixtures" / "entsoe" / "generation_NO2_2026-12-14.xml"


def _rows(series, zone="NO2"):
    return parse_generation(generation_xml(series).encode(), zone, TYPES)


def test_points_become_intervals_with_type_name_and_group():
    rows = _rows([{"psr": "B12", "points": [1000.0, 1100.5, 900.0]}])
    assert len(rows) == 3
    first = rows[0]
    assert first["zone"] == "NO2" and first["production_type"] == "B12"
    assert first["production_type_name"] == "Hydro Water Reservoir"
    assert first["production_group"] == "hydro"
    assert first["interval_start"] == datetime(2026, 12, 13, 23, tzinfo=timezone.utc)
    assert first["interval_end"] == datetime(2026, 12, 14, 0, tzinfo=timezone.utc)
    assert first["resolution"] == "PT60M" and first["generation_mw"] == 1000.0
    assert rows[2]["interval_start"] == datetime(2026, 12, 14, 1, tzinfo=timezone.utc)


def test_each_production_type_gets_its_own_rows():
    rows = _rows([{"psr": "B12", "points": [1000, 1100]}, {"psr": "B19", "points": [50, 60]}])
    assert {(r["production_type"], r["production_group"]) for r in rows} == {
        ("B12", "hydro"),
        ("B19", "wind"),
    }


def test_quarter_hour_series_keep_their_resolution():
    rows = _rows([{"psr": "B19", "points": [1, 2, 3, 4], "resolution": "PT15M"}])
    assert [r["resolution"] for r in rows] == ["PT15M"] * 4
    assert rows[1]["interval_start"] == datetime(2026, 12, 13, 23, 15, tzinfo=timezone.utc)


def test_missing_positions_stay_missing_for_ordinary_series():
    rows = _rows([{"psr": "B12", "points": [10, None, 30]}])
    assert [r["generation_mw"] for r in rows] == [10.0, 30.0]


def test_variable_block_series_repeat_the_previous_value():
    rows = _rows([{"psr": "B12", "points": [10, None, None, 40], "curve": "A03"}])
    assert [r["generation_mw"] for r in rows] == [10.0, 10.0, 10.0, 40.0]


def test_consumption_series_are_not_generation():
    rows = _rows(
        [{"psr": "B10", "points": [5, 5]}, {"psr": "B10", "points": [80, 80], "consumption": True}]
    )
    assert [r["generation_mw"] for r in rows] == [5.0, 5.0]


def test_unknown_production_types_and_other_documents_are_errors():
    with pytest.raises(ValueError, match="production type"):
        _rows([{"psr": "B99", "points": [1]}])
    with pytest.raises(ValueError, match="document type"):
        parse_generation(ACK_NO_DATA.encode(), "NO2", TYPES)
    with pytest.raises(ValueError):
        parse_generation(b"not xml", "NO2", TYPES)


def test_every_entsoe_production_code_has_a_group():
    assert sorted(TYPES) == [f"B{n:02d}" for n in range(1, 21)]
    assert {group for _, group in TYPES.values()} == {"hydro", "wind", "thermal", "solar", "other"}


@pytest.mark.skipif(not REAL.exists(), reason="no real ENTSO-E generation fixture saved")
def test_real_generation_fixture():
    rows = parse_generation(REAL.read_bytes(), "NO2", TYPES)
    assert len(rows) > 20
    assert all(r["generation_mw"] >= 0 for r in rows)
    keys = [(r["interval_start"], r["resolution"], r["production_type"]) for r in rows]
    assert len(keys) == len(set(keys))
    assert "hydro" in {r["production_group"] for r in rows}
