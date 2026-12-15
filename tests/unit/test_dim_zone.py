from pathlib import Path

import pytest

from energy_platform.gold.dim_zone import COLUMNS, build_dim_zone_merge, read_zones

PATH = Path(__file__).parents[2] / "config" / "zones.csv"


def test_the_repo_zones_file_is_valid():
    rows = read_zones(PATH)
    assert [r["zone"] for r in rows] == ["NO1", "NO2", "NO3", "NO4", "NO5"]
    assert set(rows[0]) == set(COLUMNS)
    no2 = next(r for r in rows if r["zone"] == "NO2")
    assert no2["eic_code"] == "10YNO-2--------T"  # confirmed by a successful ENTSO-E call
    assert no2["nve_area_id"] == 2


def test_a_missing_zone_is_rejected(tmp_path):
    path = tmp_path / "zones.csv"
    path.write_text("zone,zone_name,eic_code,nve_area_id\nNO1,Oslo,10YNO-1--------2,1\n")
    with pytest.raises(ValueError, match="zones"):
        read_zones(path)


def test_merge_sql_upserts():
    sql = build_dim_zone_merge("energy.gold.dim_zone", "zones_src")
    assert "ON t.zone = s.zone" in sql and "WHEN NOT MATCHED THEN INSERT (zone," in sql
