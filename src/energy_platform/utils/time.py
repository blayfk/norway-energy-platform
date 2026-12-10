"""Time helpers. Everything is stored in UTC; Oslo time is for building request windows."""

from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

OSLO = ZoneInfo("Europe/Oslo")


def local_day_window_utc(day: date, tz=OSLO):
    """UTC start (inclusive) and end (exclusive) of one local calendar day."""
    start = datetime(day.year, day.month, day.day, tzinfo=tz)
    nxt = day + timedelta(days=1)
    end = datetime(nxt.year, nxt.month, nxt.day, tzinfo=tz)
    return start.astimezone(timezone.utc), end.astimezone(timezone.utc)


def hours_in_local_day(day: date, tz=OSLO) -> int:
    """23 on the spring clock change, 25 on the autumn one, otherwise 24."""
    start, end = local_day_window_utc(day, tz)
    return int((end - start).total_seconds() // 3600)


def entsoe_period(dt: datetime) -> str:
    """Format a UTC datetime as ENTSO-E's yyyyMMddHHmm."""
    return dt.astimezone(timezone.utc).strftime("%Y%m%d%H%M")
