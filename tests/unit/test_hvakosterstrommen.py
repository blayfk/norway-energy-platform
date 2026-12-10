from datetime import date

import pytest

from ingestion.common.http import IngestionError
from ingestion.hvakosterstrommen import build_url, fetch_day, run
from tests.fakes import FakeResponse, FakeSession

GOOD = b'[{"NOK_per_kWh":1.9,"EUR_per_kWh":0.17,"EXR":10.6,"time_start":"x","time_end":"y"}]'


def test_build_url():
    assert build_url(date(2026, 12, 1), "NO2") == (
        "https://www.hvakosterstrommen.no/api/v1/prices/2026/12-01_NO2.json"
    )


def test_unknown_zone_is_rejected():
    with pytest.raises(ValueError):
        build_url(date(2026, 12, 1), "SE3")


def test_fetch_day_returns_the_raw_bytes():
    session = FakeSession([FakeResponse(200, GOOD)])
    assert fetch_day(date(2026, 12, 1), "NO2", session=session) == GOOD


def test_missing_day_returns_none():
    session = FakeSession([FakeResponse(404)])
    assert fetch_day(date(2026, 12, 2), "NO2", session=session) is None


def test_non_list_payload_is_an_error():
    session = FakeSession([FakeResponse(200, b'{"error": true}')])
    with pytest.raises(IngestionError):
        fetch_day(date(2026, 12, 1), "NO2", session=session)


def test_run_writes_one_file_per_available_day(tmp_path):
    session = FakeSession([FakeResponse(200, GOOD), FakeResponse(404), FakeResponse(200, GOOD)])
    paths = run("NO2", date(2026, 12, 1), date(2026, 12, 3), tmp_path, session=session, pause=0)
    assert len(paths) == 2
    assert all(p.exists() for p in paths)
