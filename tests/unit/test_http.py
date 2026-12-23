import pytest
import requests

from ingestion.common.http import RetryExhaustedError, get_with_retry
from tests.fakes import FakeResponse, FakeSession

URL = "https://example.test/x"


def test_retries_then_succeeds():
    session = FakeSession([FakeResponse(503), FakeResponse(503), FakeResponse(200, b"ok")])
    delays = []
    resp = get_with_retry(URL, session=session, sleep=delays.append)
    assert resp.status_code == 200
    assert session.calls == 3
    assert delays == [2.0, 4.0]


def test_retries_connection_errors():
    session = FakeSession([requests.ConnectionError("boom"), FakeResponse(200)])
    resp = get_with_retry(URL, session=session, sleep=lambda s: None)
    assert resp.status_code == 200
    assert session.calls == 2


def test_gives_up_after_max_attempts():
    session = FakeSession([FakeResponse(503)] * 3)
    with pytest.raises(RetryExhaustedError):
        get_with_retry(URL, session=session, max_attempts=3, sleep=lambda s: None)
    assert session.calls == 3


def test_non_retryable_status_is_returned_immediately():
    session = FakeSession([FakeResponse(404)])
    resp = get_with_retry(URL, session=session, sleep=lambda s: None)
    assert resp.status_code == 404
    assert session.calls == 1


def test_custom_rule_retries_a_400_that_is_really_a_backend_timeout():
    session = FakeSession([FakeResponse(400, b"Timeout deadline: 5000"), FakeResponse(200, b"ok")])

    def backend_timeout(resp):
        return resp.status_code == 400 and b"Timeout" in resp.content

    resp = get_with_retry(URL, session=session, is_retryable=backend_timeout, sleep=lambda s: None)
    assert resp.status_code == 200
    assert session.calls == 2

def test_non_standard_server_errors_are_retried_too():
    session = FakeSession([FakeResponse(599), FakeResponse(520), FakeResponse(200, b"ok")])
    resp = get_with_retry(URL, session=session, sleep=lambda s: None)
    assert resp.status_code == 200 and session.calls == 3


