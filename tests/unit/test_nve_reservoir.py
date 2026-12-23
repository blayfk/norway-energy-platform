import json
from datetime import datetime, timezone

import pytest

from ingestion.common.http import IngestionError
from ingestion.nve_reservoir import canonical_digest, fetch, run
from tests.fakes import FakeResponse, FakeSession
from tests.helpers import reservoir_record

NOW = datetime(2026, 12, 16, 14, 0, 0, tzinfo=timezone.utc)
RECORDS = [
    reservoir_record("2026-12-06", 2),
    reservoir_record("2026-12-06", 1),
    reservoir_record("2026-11-29", 2),
]


def _resp(records):
    return FakeResponse(200, json.dumps(records).encode())


def test_digest_ignores_row_order():
    assert canonical_digest(RECORDS) == canonical_digest(list(reversed(RECORDS)))
    changed = [dict(RECORDS[0], fyllingsgrad=0.9)] + RECORDS[1:]
    assert canonical_digest(changed) != canonical_digest(RECORDS)


def test_only_changed_responses_are_stored(tmp_path):
    state = tmp_path / "state.json"
    first = run(tmp_path / "raw", state, session=FakeSession([_resp(RECORDS)]), now=NOW)
    assert len(first) == 1
    assert "nve/magasinstatistikk/2026/12/16/reservoir_20261216T140000Z.json" in first[0].as_posix()
    # same data in a different order: nothing new
    second = run(
        tmp_path / "raw", state, session=FakeSession([_resp(list(reversed(RECORDS)))]), now=NOW
    )
    assert second == []
    # a revised value: stored again
    revised = [dict(RECORDS[0], fyllingsgrad=0.9)] + RECORDS[1:]
    third = run(tmp_path / "raw", state, session=FakeSession([_resp(revised)]), now=NOW)
    assert len(third) == 1


def test_bad_responses_are_errors():
    for bad in (
        FakeResponse(404),
        FakeResponse(200, b"not json"),
        FakeResponse(200, b"[]"),
        FakeResponse(200, b'[{"x": 1}]'),
    ):
        with pytest.raises(IngestionError):
            fetch(session=FakeSession([bad]))
