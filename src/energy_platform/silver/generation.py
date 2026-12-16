"""Reference parser: ENTSO-E actual generation per production type (document type A75)
-> silver.power_generation rows.

Format (ENTSO-E Transparency Platform):
  GL_MarketDocument / TimeSeries (one per production type) / Period
    timeInterval start and end (UTC, "2026-12-13T23:00Z"), resolution (PT15M or PT60M),
    Point elements with position (1-based) and quantity (MW).
A series with an outBiddingZone_Domain is consumption (for example pumping in a pumped-storage
plant), not generation, and is skipped. If the series' curveType is A03 (variable-sized blocks),
points that repeat the previous value are left out, so gaps are filled forward; for other curve
types a missing position stays missing.
"""

import csv
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta

MINUTES = {"PT15M": 15, "PT30M": 30, "PT60M": 60}
# Generation and load documents use GL_MarketDocument; price documents use Publication_MarketDocument
DOCUMENT_ROOTS = {"GL_MarketDocument", "Publication_MarketDocument"}


def _local(tag):
    return tag.rsplit("}", 1)[-1]


def _child(element, name):
    if element is None:
        return None
    return next((c for c in element if _local(c.tag) == name), None)


def _children(element, name):
    return [c for c in element if _local(c.tag) == name]


def _text(element, name):
    child = _child(element, name)
    return child.text.strip() if child is not None and child.text else None


def _utc(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def load_production_types(path):
    """psr_type -> (name, group) from config/production_types.csv."""
    with open(path, newline="", encoding="utf-8") as handle:
        return {r["psr_type"]: (r["name"], r["group"]) for r in csv.DictReader(handle)}


def parse_generation(payload, zone, production_types):
    try:
        root = ET.fromstring(payload)
    except ET.ParseError as exc:
        raise ValueError("not an XML document") from exc
    if _local(root.tag) not in DOCUMENT_ROOTS:
        raise ValueError(f"unexpected document type {_local(root.tag)}")

    rows = []
    for series in _children(root, "TimeSeries"):
        if _child(series, "outBiddingZone_Domain.mRID") is not None:
            continue  # consumption, not generation
        psr_type = _text(_child(series, "MktPSRType"), "psrType")
        if psr_type not in production_types:
            raise ValueError(f"unknown production type {psr_type!r}")
        name, group = production_types[psr_type]
        fill_forward = _text(series, "curveType") == "A03"
        for period in _children(series, "Period"):
            interval = _child(period, "timeInterval")
            start, end = _utc(_text(interval, "start")), _utc(_text(interval, "end"))
            resolution = _text(period, "resolution")
            if resolution not in MINUTES:
                raise ValueError(f"unsupported resolution {resolution!r}")
            step = timedelta(minutes=MINUTES[resolution])
            points = {
                int(_text(p, "position")): float(_text(p, "quantity"))
                for p in _children(period, "Point")
            }
            last = None
            for position in range(1, (end - start) // step + 1):
                value = points.get(position)
                if value is None and fill_forward:
                    value = last
                if value is None:
                    continue
                last = value
                interval_start = start + (position - 1) * step
                rows.append(
                    {
                        "zone": zone,
                        "interval_start": interval_start,
                        "interval_end": interval_start + step,
                        "resolution": resolution,
                        "production_type": psr_type,
                        "production_type_name": name,
                        "production_group": group,
                        "generation_mw": value,
                    }
                )
    return rows
