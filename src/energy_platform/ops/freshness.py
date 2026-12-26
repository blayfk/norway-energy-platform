"""Freshness rules for the platform's datasets (week 5).

A dataset is fresh when its latest data point is recent enough. Two kinds of rule:

* ``lag``: age of the latest timestamp must stay under warn/fail thresholds (hours).
* ``horizon``: day-ahead prices must reach a required point in time. Today's prices are
  always required; tomorrow's are required once it is past 15:00 Oslo time (they are
  published around 13:00 and the daily pipeline runs 14:30).

Latest timestamps are read from Spark as epoch seconds, so there is no time zone
ambiguity between the driver and the session.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from energy_platform.gold.fct_zone_hour import Tables

OSLO = ZoneInfo("Europe/Oslo")
TOMORROW_REQUIRED_AFTER_LOCAL_HOUR = 15

OK, WARN, FAIL = "OK", "WARN", "FAIL"


@dataclass(frozen=True)
class OpsTables(Tables):
    fct_zone_hour: str = "energy.gold.fct_zone_hour"


@dataclass(frozen=True)
class Rule:
    dataset: str
    table_attr: str  # attribute name on OpsTables
    ts_column: str  # column holding the timestamp whose MAX is the "latest" point
    kind: str  # "lag" or "horizon"
    by_zone: bool
    warn_hours: float = 0.0
    fail_hours: float = 0.0


RULES: tuple[Rule, ...] = (
    Rule("prices", "power_price", "interval_end", "horizon", True),
    Rule("generation", "power_generation", "interval_end", "lag", True, 12, 36),
    Rule("observations", "met_observation", "observed_at", "lag", False, 12, 36),
    Rule("forecasts", "met_forecast", "issued_at", "lag", False, 7, 13),
    Rule("reservoir", "reservoir", "published_at", "lag", True, 8 * 24, 10 * 24),
    Rule("fct_zone_hour", "fct_zone_hour", "_built_at", "lag", True, 30, 50),
)


@dataclass(frozen=True)
class Result:
    dataset: str
    zone: str | None
    latest_utc: datetime | None
    age_hours: float | None
    status: str
    detail: str


def _end_of_local_day(
    day,
) -> datetime:
    nxt = datetime(day.year, day.month, day.day, tzinfo=OSLO) + timedelta(days=1)
    return datetime(nxt.year, nxt.month, nxt.day, tzinfo=OSLO).astimezone(timezone.utc)


def evaluate(rule: Rule, zone: str | None, latest_epoch: float | None, now_utc: datetime) -> Result:
    """Judge one dataset (and zone) at ``now_utc``."""
    if now_utc.tzinfo is None:
        raise ValueError("now_utc must be timezone-aware")
    if latest_epoch is None:
        return Result(rule.dataset, zone, None, None, FAIL, "no data")
    latest = datetime.fromtimestamp(latest_epoch, tz=timezone.utc)
    age = (now_utc - latest).total_seconds() / 3600

    if rule.kind == "lag":
        if age > rule.fail_hours:
            return Result(
                rule.dataset,
                zone,
                latest,
                age,
                FAIL,
                f"latest data is {age:.1f} h old (fail above {rule.fail_hours:g} h)",
            )
        if age > rule.warn_hours:
            return Result(
                rule.dataset,
                zone,
                latest,
                age,
                WARN,
                f"latest data is {age:.1f} h old (warn above {rule.warn_hours:g} h)",
            )
        return Result(rule.dataset, zone, latest, age, OK, f"latest data is {age:.1f} h old")

    if rule.kind == "horizon":
        # Day-ahead prices end in the future, so an age is meaningless (it would be negative).
        age = None
        local_now = now_utc.astimezone(OSLO)
        need_fail = _end_of_local_day(local_now.date())
        need_warn = need_fail
        if local_now.hour >= TOMORROW_REQUIRED_AFTER_LOCAL_HOUR:
            need_warn = _end_of_local_day(local_now.date() + timedelta(days=1))
        if latest < need_fail:
            return Result(
                rule.dataset,
                zone,
                latest,
                age,
                FAIL,
                f"prices end {latest:%Y-%m-%d %H:%M} UTC, today is not covered",
            )
        if latest < need_warn:
            return Result(
                rule.dataset,
                zone,
                latest,
                age,
                WARN,
                f"prices end {latest:%Y-%m-%d %H:%M} UTC, tomorrow is not covered yet",
            )
        return Result(
            rule.dataset, zone, latest, age, OK, f"prices end {latest:%Y-%m-%d %H:%M} UTC"
        )

    raise ValueError(f"unknown rule kind {rule.kind!r}")


def build_latest_sql(rule: Rule, t: OpsTables, zones: list[str]) -> str:
    """One row per zone (or a single row) with the latest timestamp as epoch seconds."""
    for z in zones:
        if not (len(z) == 3 and z.startswith("NO") and z[2].isdigit()):
            raise ValueError(f"bad zone {z!r}")
    table = getattr(t, rule.table_attr)
    if rule.by_zone:
        zl = ", ".join(f"'{z}'" for z in zones)
        return (
            f"SELECT zone, unix_timestamp(MAX({rule.ts_column})) AS latest_epoch "
            f"FROM {table} WHERE zone IN ({zl}) GROUP BY zone"
        )
    return (
        f"SELECT CAST(NULL AS STRING) AS zone, unix_timestamp(MAX({rule.ts_column})) AS latest_epoch "
        f"FROM {table}"
    )


def evaluate_rows(
    rule: Rule,
    rows: list[tuple[str | None, int | float | None]],
    zones: list[str],
    now_utc: datetime,
) -> list[Result]:
    """Turn query rows into results; a zone with no row at all is a FAIL."""
    if not rule.by_zone:
        latest = rows[0][1] if rows else None
        return [evaluate(rule, None, latest, now_utc)]
    seen = dict(rows)
    return [evaluate(rule, z, seen.get(z), now_utc) for z in zones]


def worst(results: list[Result]) -> str:
    statuses = {r.status for r in results}
    return FAIL if FAIL in statuses else WARN if WARN in statuses else OK
