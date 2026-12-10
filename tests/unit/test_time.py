from datetime import date, datetime, timezone

from energy_platform.utils.time import entsoe_period, hours_in_local_day, local_day_window_utc


def test_winter_day_window():
    start, end = local_day_window_utc(date(2026, 12, 1))
    assert start == datetime(2026, 11, 30, 23, tzinfo=timezone.utc)
    assert end == datetime(2026, 12, 1, 23, tzinfo=timezone.utc)


def test_summer_day_window():
    start, end = local_day_window_utc(date(2026, 6, 15))
    assert start == datetime(2026, 6, 14, 22, tzinfo=timezone.utc)
    assert end == datetime(2026, 6, 15, 22, tzinfo=timezone.utc)


def test_hours_in_local_day():
    assert hours_in_local_day(date(2026, 12, 1)) == 24
    assert hours_in_local_day(date(2026, 3, 29)) == 23  # spring clock change
    assert hours_in_local_day(date(2026, 10, 25)) == 25  # autumn clock change


def test_entsoe_period_format():
    assert entsoe_period(datetime(2025, 12, 4, 23, tzinfo=timezone.utc)) == "202512042300"
