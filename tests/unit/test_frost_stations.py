import csv
import json

import pytest

from ingestion.common.http import IngestionError
from ingestion.frost_stations import FIELDS, build_rows, fetch_sources, write_csv
from tests.fakes import FakeResponse, FakeSession

PAYLOAD = {
    "data": [
        {
            "id": "SN47300",
            "name": "UTSIRA FYR",
            "masl": 55,
            "geometry": {"@type": "Point", "coordinates": [4.8783, 59.3077]},
        },
        {
            "id": "SN42160",
            "name": "LISTA FYR",
            "masl": 14,
            "geometry": {"@type": "Point", "coordinates": [6.56666, 58.10666]},
        },
        {
            "id": "SN40880",
            "name": "HOVDEN - LUNDANE",
            "masl": 841,
            "geometry": {"@type": "Point", "coordinates": [7.3, 59.55]},
        },
    ]
}


def test_rows_match_the_dim_location_columns():
    rows = build_rows(PAYLOAD)
    assert [r["location_id"] for r in rows] == ["no2_utsira", "no2_lista", "no2_hovden"]
    assert set(rows[0]) == set(FIELDS)
    utsira = rows[0]
    assert (utsira["latitude"], utsira["longitude"], utsira["elevation_m"]) == (59.3077, 4.8783, 55)
    assert rows[1]["latitude"] == 58.1067  # rounded to 4 decimals
    assert rows[2]["elevation_m"] == 841
    assert {r["zone"] for r in rows} == {"NO2"}


def test_missing_station_is_an_error():
    payload = {"data": PAYLOAD["data"][:2]}
    with pytest.raises(ValueError, match="SN40880"):
        build_rows(payload)


def test_missing_coordinates_is_an_error():
    broken = {"data": [{"id": "SN47300", "masl": 55}] + PAYLOAD["data"][1:]}
    with pytest.raises(ValueError):
        build_rows(broken)


def test_csv_is_written_with_header(tmp_path):
    out = tmp_path / "locations.csv"
    write_csv(build_rows(PAYLOAD), out)
    with open(out, newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 3
    assert rows[2]["station_id"] == "SN40880"
    assert rows[0]["is_active"] == "true"


def test_fetch_sources_parses_the_response():
    session = FakeSession([FakeResponse(200, json.dumps(PAYLOAD).encode())])
    payload = fetch_sources(["SN47300"], "client-id", session=session)
    assert len(payload["data"]) == 3


def test_fetch_sources_rejects_an_unauthorised_response():
    session = FakeSession([FakeResponse(401, b"")])
    with pytest.raises(IngestionError):
        fetch_sources(["SN47300"], "bad", session=session)
