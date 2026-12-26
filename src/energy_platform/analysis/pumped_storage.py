"""Check for D-018: does a missing B10 (pumped storage) generation value mean 'pumping'?

ENTSO-E A75 delivers a generation series (inBiddingZone) and, for pumped storage, a
consumption series (outBiddingZone) for the same production type. D-018 says an interval with
no generation value counts as 0 MW. That is right if the missing intervals are the ones where
the plant is pumping (a consumption value exists) and wrong if they are plain data gaps.

``b10_intervals`` reads one A75 document and returns the quarter-hours (or hours) that have a
generation value and those that have a consumption value. ``classify`` compares them.
"""

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

PUMPED_STORAGE = "B10"
_RESOLUTION = re.compile(r"^PT(\d+)([MH])$")


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _resolution(text: str) -> timedelta:
    match = _RESOLUTION.match(text)
    if not match:
        raise ValueError(f"unsupported resolution {text!r}")
    amount = int(match.group(1))
    return timedelta(minutes=amount) if match.group(2) == "M" else timedelta(hours=amount)


def _utc(text: str) -> datetime:
    return datetime.strptime(text, "%Y-%m-%dT%H:%MZ").replace(tzinfo=timezone.utc)


def _text(element: ET.Element, name: str) -> str | None:
    for child in element.iter():
        if _local(child.tag) == name and child.text:
            return child.text.strip()
    return None


@dataclass(frozen=True)
class B10Intervals:
    generation: frozenset[datetime]
    consumption: frozenset[datetime]
    curve_types: frozenset[str]
    resolutions: frozenset[str]
    window_start: datetime | None
    window_end: datetime | None


def b10_intervals(xml_text: str) -> B10Intervals:
    """Intervals with a B10 generation value and with a B10 consumption value."""
    root = ET.fromstring(xml_text)
    generation: set[datetime] = set()
    consumption: set[datetime] = set()
    curves: set[str] = set()
    resolutions: set[str] = set()
    starts: list[datetime] = []
    ends: list[datetime] = []
    for series in (e for e in root.iter() if _local(e.tag) == "TimeSeries"):
        if _text(series, "psrType") != PUMPED_STORAGE:
            continue
        is_consumption = any(_local(c.tag) == "outBiddingZone_Domain.mRID" for c in series)
        target = consumption if is_consumption else generation
        curve = _text(series, "curveType")
        if curve:
            curves.add(curve)
        for period in (e for e in series.iter() if _local(e.tag) == "Period"):
            interval = next(e for e in period if _local(e.tag) == "timeInterval")
            start, end = _text(interval, "start"), _text(interval, "end")
            res_text = _text(period, "resolution") or ""
            step = _resolution(res_text)
            resolutions.add(res_text)
            starts.append(_utc(start))
            ends.append(_utc(end))
            for point in (e for e in period if _local(e.tag) == "Point"):
                position = int(_text(point, "position"))
                if _text(point, "quantity") is not None:
                    target.add(_utc(start) + (position - 1) * step)
    return B10Intervals(
        frozenset(generation),
        frozenset(consumption),
        frozenset(curves),
        frozenset(resolutions),
        min(starts) if starts else None,
        max(ends) if ends else None,
    )


def classify(found: B10Intervals, expected: list[datetime]) -> dict[str, int]:
    """Count the expected intervals by what ENTSO-E delivered for B10."""
    both = gen_only = cons_only = neither = 0
    for moment in expected:
        has_gen, has_cons = moment in found.generation, moment in found.consumption
        if has_gen and has_cons:
            both += 1
        elif has_gen:
            gen_only += 1
        elif has_cons:
            cons_only += 1
        else:
            neither += 1
    return {
        "generation_only": gen_only,
        "consumption_only": cons_only,
        "both": both,
        "neither": neither,
    }


def expected_intervals(start: datetime, end: datetime, step: timedelta) -> list[datetime]:
    out, moment = [], start
    while moment < end:
        out.append(moment)
        moment += step
    return out
