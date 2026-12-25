"""Reference parser: NVE Magasinstatistikk JSON -> silver.reservoir_weekly rows.

What the data looks like (checked against NVE sample records):
  * dato_Id is the SUNDAY that ends the ISO week (2020-11-15 is a Sunday, ISO week 46).
  * fyllingsgrad is a fraction; we store percent. It is normally 0 to 1 but can exceed 1 when
    a reservoir holds more than its nominal capacity (real rows reach about 102 percent, and
    the stored energy then exceeds the capacity too), so values above 100 are kept.
  * omrType "EL" are the electricity price areas; omrnr 1 to 5 are NO1 to NO5
    (capacities in the samples fit: area 1 about 6 TWh, area 3 about 9, area 4 about 21).
  * Values are published on Wednesday at 13:00 Oslo time, for the week that ended the Sunday
    before. published_at records that moment so later joins cannot use a value early.
"""

import json
from datetime import date, datetime, time, timedelta, timezone

from energy_platform.utils.time import OSLO

ZONE_BY_AREA = {1: "NO1", 2: "NO2", 3: "NO3", 4: "NO4", 5: "NO5"}
PUBLISH_DELAY_DAYS = 3  # Sunday + 3 days = Wednesday
PUBLISH_TIME = time(13, 0)


def published_at(week_end: date) -> datetime:
    local = datetime.combine(
        week_end + timedelta(days=PUBLISH_DELAY_DAYS), PUBLISH_TIME, tzinfo=OSLO
    )
    return local.astimezone(timezone.utc)


def _percent(fraction):
    return None if fraction is None else round(fraction * 100, 6)


def parse_reservoir(payload):
    """One row per price area and week. Non-electricity areas are ignored."""
    try:
        records = json.loads(payload)
        if not isinstance(records, list):
            raise TypeError
    except (ValueError, TypeError) as exc:
        raise ValueError("not an NVE reservoir document") from exc

    rows = []
    for record in records:
        if record.get("omrType") != "EL":
            continue
        area = record.get("omrnr")
        zone = ZONE_BY_AREA.get(area)
        if zone is None:
            raise ValueError(f"unknown electricity area number {area!r}")
        try:
            week_end = date.fromisoformat(str(record["dato_Id"])[:10])
            iso_year, iso_week = int(record["iso_aar"]), int(record["iso_uke"])
        except (KeyError, ValueError) as exc:
            raise ValueError(f"unreadable week in record {record!r}") from exc
        calendar = week_end.isocalendar()
        if week_end.isoweekday() != 7 or (calendar[0], calendar[1]) != (iso_year, iso_week):
            raise ValueError(
                f"{week_end} is not the Sunday of ISO week {iso_year}-{iso_week} (area {area})"
            )
        fill = _percent(record.get("fyllingsgrad"))
        if fill is None:
            raise ValueError(f"missing fill level for {zone} week ending {week_end}")
        rows.append(
            {
                "zone": zone,
                "week_start": week_end - timedelta(days=6),
                "week_end": week_end,
                "iso_year": iso_year,
                "iso_week": iso_week,
                "fill_pct": fill,
                "capacity_twh": record.get("kapasitet_TWh"),
                "energy_twh": record.get("fylling_TWh"),
                "fill_pct_prev_week": _percent(record.get("fyllingsgrad_forrige_uke")),
                "published_at": published_at(week_end),
            }
        )
    return rows
