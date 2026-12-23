import json
from datetime import date, datetime, timezone

import pytest

from ingestion.common.http import IngestionError
from ingestion.frost_observations import (
    date_chunks,
    fetch_chunk,
    load_station_locations,
    run,
)
from tests.fakes import FakeResponse, FakeSession

NOW = datetime(2026, 12, 12, 15, 0, 0, tzinfo=timezone.utc)
GOOD = json.dumps({"@type": "ObservationResponse", "data": [{"sourceId": "SN47300:0"}]}).encode()


@pytest.fixture
def locations_csv(tmp_path):
    path = tmp_path / "locations.csv"
    path.write_text(
        "location_id,location_name,location_type,latitude,longitude,elevation_m,zone,"
        "station_id,weight,is_active\n"
        "no2_utsira,Utsira,both,59.3065,4.8723,55,NO2,SN47300,1.0,true\n"
        "no2_lista,Lista,both,58.109,6.5675,14,NO2,SN42160,1.0,true\n"
        "no2_old,Old,both,58.0,7.0,10,NO2,SN1,1.0,false\n"
        "no2_nostation,Fcst,forecast_point,58.0,7.0,10,NO2,,1.0,true\n"
    )
    return path


def test_only_active_stations_with_an_id_are_used(locations_csv):
    ids = [r["station_id"] for r in load_station_locations(locations_csv)]
    assert ids == ["SN47300", "SN42160"]


def test_chunks_are_contiguous_and_end_exactly_at_the_end_date():
    chunks = list(date_chunks(date(2026, 11, 1), date(2027, 1, 1), days=30))
    assert chunks == [
        (date(2026, 11, 1), date(2026, 12, 1)),
        (date(2026, 12, 1), date(2026, 12, 31)),
        (date(2026, 12, 31), date(2027, 1, 1)),
    ]
    assert list(date_chunks(date(2026, 12, 1), date(2026, 12, 1))) == []


def test_request_parameters_and_login():
    seen = {}

    class Recording(FakeSession):
        def get(self, url, **kwargs):
            seen.update(kwargs)
            return super().get(url, **kwargs)

    session = Recording([FakeResponse(200, GOOD)])
    out = fetch_chunk("SN47300", date(2026, 12, 1), date(2026, 12, 2), "cid", session=session)
    assert out == GOOD
    assert seen["auth"] == ("cid", "")
    params = seen["params"]
    assert params["sources"] == "SN47300"
    assert params["referencetime"] == "2026-12-01T00:00:00Z/2026-12-02T00:00:00Z"
    assert "sum(precipitation_amount PT1H)" in params["elements"]
    assert params["timeresolutions"] == "PT1H"


def test_no_data_responses_return_none():
    for status in (404, 412):
        session = FakeSession([FakeResponse(status)])
        assert (
            fetch_chunk("SN1", date(2026, 12, 1), date(2026, 12, 2), "c", session=session) is None
        )


def test_auth_failure_and_bad_payload_are_errors():
    with pytest.raises(IngestionError):
        fetch_chunk(
            "SN1",
            date(2026, 12, 1),
            date(2026, 12, 2),
            "c",
            session=FakeSession([FakeResponse(401)]),
        )
    with pytest.raises(IngestionError):
        fetch_chunk(
            "SN1",
            date(2026, 12, 1),
            date(2026, 12, 2),
            "c",
            session=FakeSession([FakeResponse(200, b'{"x": 1}')]),
        )


def test_run_writes_one_file_per_station_and_window(locations_csv, tmp_path):
    session = FakeSession([FakeResponse(200, GOOD)] * 4)
    paths = run(
        locations_csv,
        date(2026, 12, 1),
        date(2026, 12, 4),
        tmp_path / "raw",
        session=session,
        client_id="c",
        chunk_days=2,
        pause=0,
        now=NOW,
    )
    # 2 stations x 2 windows (Dec 1-3 and Dec 3-4)
    assert len(paths) == 4
    names = sorted(p.name for p in paths)
    assert names[0] == "SN42160_20261201_20261203_20261212T150000Z.json"
    assert "frost/observations/2026/12/01" in paths[0].as_posix()
    assert session.calls == 4


def test_run_requires_a_client_id(locations_csv, tmp_path, monkeypatch):
    monkeypatch.delenv("FROST_CLIENT_ID", raising=False)
    with pytest.raises(IngestionError, match="FROST_CLIENT_ID"):
        run(locations_csv, date(2026, 12, 1), date(2026, 12, 2), tmp_path, session=FakeSession([]))
