import json
from datetime import datetime, timezone

import pytest

from ingestion.common.http import IngestionError
from ingestion.met_forecast import (
    fetch_location,
    load_locations,
    load_state,
    request_params,
    run,
)
from tests.fakes import FakeResponse, FakeSession

NOW = datetime(2026, 12, 12, 15, 0, 0, tzinfo=timezone.utc)
UA = "norway-energy-platform/0.1 test@example.com"
GOOD = json.dumps(
    {"properties": {"meta": {"updated_at": "2026-12-12T14:30:00Z"}, "timeseries": [{"x": 1}]}}
).encode()
UTSIRA = {
    "location_id": "no2_utsira",
    "latitude": "59.3065",
    "longitude": "4.8723",
    "elevation_m": "55",
}


@pytest.fixture
def locations_csv(tmp_path):
    path = tmp_path / "locations.csv"
    path.write_text(
        "location_id,location_name,location_type,latitude,longitude,elevation_m,zone,"
        "station_id,weight,is_active\n"
        "no2_utsira,Utsira,both,59.3065,4.8723,55,NO2,SN47300,1.0,true\n"
        "no2_lista,Lista,both,58.109,6.5675,14,NO2,SN42160,1.0,true\n"
        "no2_old,Old,both,58.0,7.0,10,NO2,SN1,1.0,false\n"
        "no2_obsonly,Obs,station,58.0,7.0,10,NO2,SN2,1.0,true\n"
    )
    return path


def test_only_active_forecast_locations_are_loaded(locations_csv):
    assert [r["location_id"] for r in load_locations(locations_csv)] == [
        "no2_utsira",
        "no2_lista",
    ]


def test_request_params_use_four_decimals_and_altitude():
    assert request_params(UTSIRA) == {"lat": "59.3065", "lon": "4.8723", "altitude": "55"}
    no_height = {**UTSIRA, "elevation_m": ""}
    assert "altitude" not in request_params(no_height)


def test_no_request_while_the_previous_response_has_not_expired():
    session = FakeSession([])
    entry = {"expires": "Sat, 12 Dec 2026 15:30:00 GMT", "last_modified": "x"}
    payload, new_entry = fetch_location(UTSIRA, entry, session=session, user_agent=UA, now=NOW)
    assert payload is None
    assert session.calls == 0
    assert new_entry == entry


def test_expired_entry_sends_if_modified_since_and_stores_new_headers():
    seen = {}

    class Recording(FakeSession):
        def get(self, url, **kwargs):
            seen.update(kwargs)
            return super().get(url, **kwargs)

    session = Recording([FakeResponse(200, GOOD, {"Last-Modified": "L2", "Expires": "E2"})])
    entry = {"expires": "Sat, 12 Dec 2026 14:00:00 GMT", "last_modified": "L1"}
    payload, new_entry = fetch_location(UTSIRA, entry, session=session, user_agent=UA, now=NOW)
    assert payload == GOOD
    assert seen["headers"]["If-Modified-Since"] == "L1"
    assert seen["headers"]["User-Agent"] == UA
    assert new_entry == {"last_modified": "L2", "expires": "E2"}


def test_not_modified_returns_nothing_but_refreshes_expiry():
    session = FakeSession([FakeResponse(304, b"", {"Expires": "E3"})])
    entry = {"expires": "Sat, 12 Dec 2026 14:00:00 GMT", "last_modified": "L1"}
    payload, new_entry = fetch_location(UTSIRA, entry, session=session, user_agent=UA, now=NOW)
    assert payload is None
    assert new_entry["expires"] == "E3"
    assert new_entry["last_modified"] == "L1"


def test_unexpected_status_and_bad_payload_are_errors():
    with pytest.raises(IngestionError):
        fetch_location(UTSIRA, {}, session=FakeSession([FakeResponse(403)]), user_agent=UA, now=NOW)
    with pytest.raises(IngestionError):
        fetch_location(
            UTSIRA,
            {},
            session=FakeSession([FakeResponse(200, b'{"a": 1}')]),
            user_agent=UA,
            now=NOW,
        )


def test_run_writes_raw_files_and_remembers_state(locations_csv, tmp_path):
    session = FakeSession(
        [
            FakeResponse(
                200, GOOD, {"Last-Modified": "L1", "Expires": "Sat, 12 Dec 2026 16:00:00 GMT"}
            ),
            FakeResponse(
                200, GOOD, {"Last-Modified": "L2", "Expires": "Sat, 12 Dec 2026 16:00:00 GMT"}
            ),
        ]
    )
    out, state = tmp_path / "raw", tmp_path / "state" / "met.json"
    paths = run(locations_csv, out, state, session=session, user_agent=UA, now=NOW, pause=0)
    assert len(paths) == 2
    assert paths[0].name == "no2_utsira_20261212T150000Z.json"
    assert "met/locationforecast/2026/12/12" in paths[0].as_posix()
    assert load_state(state)["no2_lista"]["last_modified"] == "L2"

    # a second run before expiry makes no requests at all
    again = run(locations_csv, out, state, session=FakeSession([]), user_agent=UA, now=NOW, pause=0)
    assert again == []


def test_run_requires_an_identifying_user_agent(locations_csv, tmp_path, monkeypatch):
    monkeypatch.delenv("MET_USER_AGENT", raising=False)
    with pytest.raises(IngestionError, match="MET_USER_AGENT"):
        run(locations_csv, tmp_path / "raw", tmp_path / "s.json", session=FakeSession([]))
