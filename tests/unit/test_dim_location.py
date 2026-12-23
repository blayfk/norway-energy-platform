from pathlib import Path

import pytest

from energy_platform.gold.dim_location import COLUMNS, build_dim_location_merge, read_locations

HEADER = (
    "location_id,location_name,location_type,latitude,longitude,elevation_m,zone,"
    "station_id,weight,is_active\n"
)
GOOD = "no2_utsira,Utsira,both,59.3065,4.8723,55,NO2,SN47300,1.0,true\n"


def _csv(tmp_path, *lines):
    path = tmp_path / "locations.csv"
    path.write_text(HEADER + "".join(lines))
    return path


def test_rows_are_typed(tmp_path):
    rows = read_locations(_csv(tmp_path, GOOD, "no2_x,X,forecast_point,58.0,7.0,,NO2,,2.5,false\n"))
    assert set(rows[0]) == set(COLUMNS)
    assert rows[0]["latitude"] == 59.3065 and rows[0]["elevation_m"] == 55
    assert rows[0]["is_active"] is True and rows[0]["station_id"] == "SN47300"
    assert rows[1]["elevation_m"] is None and rows[1]["station_id"] is None
    assert rows[1]["weight"] == 2.5 and rows[1]["is_active"] is False


@pytest.mark.parametrize(
    "line,message",
    [
        ("no2_utsira,U,both,59.3,4.8,55,NO2,SN1,1.0,true\n" * 2, "duplicate"),
        ("a,A,both,59.3,4.8,55,NO9,SN1,1.0,true\n", "unknown zone"),
        ("a,A,rooftop,59.3,4.8,55,NO2,SN1,1.0,true\n", "location_type"),
        ("a,A,both,59.3,4.8,55,NO2,SN1,0,true\n", "weight"),
        ("a,A,both,95.0,4.8,55,NO2,SN1,1.0,true\n", "out of range"),
        ("a,A,station,59.3,4.8,55,NO2,,1.0,true\n", "station_id"),
        ("a,A,both,abc,4.8,55,NO2,SN1,1.0,true\n", "bad row"),
    ],
)
def test_bad_rows_are_rejected(tmp_path, line, message):
    with pytest.raises(ValueError, match=message):
        read_locations(_csv(tmp_path, line))


def test_the_repo_config_file_is_valid():
    path = Path(__file__).parents[2] / "config" / "locations.csv"
    assert path.exists(), "config/locations.csv is missing (is it git-ignored?)"
    rows = read_locations(path)
    assert {r["zone"] for r in rows} == {"NO2"}
    assert len(rows) >= 3


def test_merge_sql_upserts_and_deactivates_missing_locations():
    sql = build_dim_location_merge("energy.gold.dim_location", "locations_src")
    assert "ON t.location_id = s.location_id" in sql
    assert "WHEN MATCHED AND NOT (" in sql
    assert "WHEN NOT MATCHED THEN INSERT (location_id," in sql
    assert "WHEN NOT MATCHED BY SOURCE AND t.is_active" in sql
    assert "is_active = false" in sql
