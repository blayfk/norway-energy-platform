from datetime import date, datetime, timezone

import pytest

from ingestion.common.http import IngestionError
from ingestion.entsoe import (
    ack_reason,
    fetch_generation_day,
    is_backend_timeout,
    run,
    zone_eic_codes,
)
from tests.fakes import FakeResponse, FakeSession
from tests.helpers import ACK_BAD_PARAMETER, ACK_NO_DATA, ACK_TIMEOUT, generation_xml

NOW = datetime(2026, 12, 15, 12, 0, 0, tzinfo=timezone.utc)
GOOD = generation_xml([{"psr": "B12", "points": [1, 2]}]).encode()
NO_SLEEP = lambda s: None


def test_acknowledgement_documents_are_recognised():
    assert ack_reason(ACK_TIMEOUT.encode())[0] == "999"
    assert "Timeout" in ack_reason(ACK_TIMEOUT.encode())[1]
    assert ack_reason(GOOD) is None
    assert ack_reason(b"not xml") is None


def test_only_backend_timeouts_are_retried():
    assert is_backend_timeout(FakeResponse(400, ACK_TIMEOUT.encode()))
    assert not is_backend_timeout(FakeResponse(400, ACK_BAD_PARAMETER.encode()))
    assert not is_backend_timeout(FakeResponse(200, ACK_NO_DATA.encode()))
    assert not is_backend_timeout(FakeResponse(200, GOOD))


def test_a_timeout_is_retried_until_data_arrives():
    session = FakeSession(
        [
            FakeResponse(400, ACK_TIMEOUT.encode()),
            FakeResponse(400, ACK_TIMEOUT.encode()),
            FakeResponse(200, GOOD),
        ]
    )
    out = fetch_generation_day(
        "NO2", "10YNO-2--------T", date(2026, 12, 14), "tok", session=session, sleep=NO_SLEEP
    )
    assert out == GOOD and session.calls == 3


def test_no_matching_data_is_none_and_other_reasons_are_errors():
    none = FakeSession([FakeResponse(200, ACK_NO_DATA.encode())])
    assert (
        fetch_generation_day("NO2", "e", date(2026, 12, 14), "t", session=none, sleep=NO_SLEEP)
        is None
    )
    bad = FakeSession([FakeResponse(400, ACK_BAD_PARAMETER.encode())])
    with pytest.raises(IngestionError, match="not valid"):
        fetch_generation_day("NO2", "e", date(2026, 12, 14), "t", session=bad, sleep=NO_SLEEP)
    unauthorised = FakeSession([FakeResponse(401, b"Unauthorized")])
    with pytest.raises(IngestionError, match="401"):
        fetch_generation_day(
            "NO2", "e", date(2026, 12, 14), "t", session=unauthorised, sleep=NO_SLEEP
        )


def test_request_uses_the_oslo_day_and_the_generation_parameters():
    seen = {}

    class Recording(FakeSession):
        def get(self, url, **kwargs):
            seen.update(kwargs)
            return super().get(url, **kwargs)

    fetch_generation_day(
        "NO2",
        "10YNO-2--------T",
        date(2026, 12, 14),
        "tok",
        session=Recording([FakeResponse(200, GOOD)]),
        sleep=NO_SLEEP,
    )
    params = seen["params"]
    assert params["documentType"] == "A75" and params["processType"] == "A16"
    assert params["in_Domain"] == "10YNO-2--------T"
    assert params["periodStart"] == "202612132300" and params["periodEnd"] == "202612142300"
    assert params["securityToken"] == "tok"


def test_the_clock_change_day_spans_23_hours():
    seen = {}

    class Recording(FakeSession):
        def get(self, url, **kwargs):
            seen.update(kwargs)
            return super().get(url, **kwargs)

    fetch_generation_day(
        "NO2",
        "e",
        date(2026, 3, 29),
        "t",
        session=Recording([FakeResponse(200, GOOD)]),
        sleep=NO_SLEEP,
    )
    assert seen["params"]["periodStart"] == "202603282300"
    assert seen["params"]["periodEnd"] == "202603292200"


def test_run_writes_one_xml_file_per_day_with_data(tmp_path):
    session = FakeSession(
        [FakeResponse(200, GOOD), FakeResponse(200, ACK_NO_DATA.encode()), FakeResponse(200, GOOD)]
    )
    paths = run(
        "NO2",
        date(2026, 12, 12),
        date(2026, 12, 15),
        tmp_path / "raw",
        zones_path="config/zones.csv",
        token="tok",
        session=session,
        pause=0,
        sleep=NO_SLEEP,
        now=NOW,
    )
    assert len(paths) == 2
    assert paths[0].name == "NO2_20261215T120000Z.xml"
    assert "entsoe/generation_per_type/2026/12/12" in paths[0].as_posix()


def test_run_needs_a_token_and_a_known_zone(tmp_path, monkeypatch):
    monkeypatch.delenv("ENTSOE_TOKEN", raising=False)
    with pytest.raises(IngestionError, match="ENTSOE_TOKEN"):
        run("NO2", date(2026, 12, 12), date(2026, 12, 13), tmp_path, session=FakeSession([]))
    with pytest.raises(IngestionError, match="zone"):
        run(
            "XX9",
            date(2026, 12, 12),
            date(2026, 12, 13),
            tmp_path,
            token="t",
            zones_path="config/zones.csv",
            session=FakeSession([]),
        )


def test_zone_codes_come_from_the_config_file():
    assert zone_eic_codes("config/zones.csv")["NO2"] == "10YNO-2--------T"


def test_the_token_never_appears_in_an_error_message():
    bad = FakeSession([FakeResponse(403, b"denied for key secret-token-123")])
    with pytest.raises(IngestionError) as excinfo:
        fetch_generation_day(
            "NO2", "e", date(2026, 12, 14), "secret-token-123", session=bad, sleep=NO_SLEEP
        )
    assert "secret-token-123" not in str(excinfo.value)
