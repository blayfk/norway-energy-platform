from datetime import date, datetime, timezone

from ingestion.common.storage import write_raw


def test_raw_file_layout_and_content(tmp_path):
    fetched = datetime(2026, 12, 10, 21, 30, 5, tzinfo=timezone.utc)
    path = write_raw(
        tmp_path,
        "hvakosterstrommen",
        "day_ahead_prices",
        date(2026, 12, 1),
        "NO2",
        b"[]",
        fetched_at=fetched,
    )
    expected = (
        tmp_path
        / "hvakosterstrommen"
        / "day_ahead_prices"
        / "2026"
        / "12"
        / "01"
        / "NO2_20261210T213005Z.json"
    )
    assert path == expected
    assert path.read_bytes() == b"[]"


def test_two_fetches_never_overwrite_each_other(tmp_path):
    first = write_raw(
        tmp_path,
        "s",
        "d",
        date(2026, 12, 1),
        "NO2",
        b"a",
        fetched_at=datetime(2026, 12, 2, 8, 0, 0, tzinfo=timezone.utc),
    )
    second = write_raw(
        tmp_path,
        "s",
        "d",
        date(2026, 12, 1),
        "NO2",
        b"b",
        fetched_at=datetime(2026, 12, 2, 9, 0, 0, tzinfo=timezone.utc),
    )
    assert first != second
    assert first.read_bytes() == b"a"
