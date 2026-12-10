"""Fetch day-ahead prices from hvakosterstrommen.no and store the raw JSON.

Usage (from the repo root):
    python -m ingestion.hvakosterstrommen --zone NO2 --start 2026-11-01 --end 2026-11-30 --out data/raw
"""

import argparse
import json
import logging
import os
import time
from datetime import date, datetime, timedelta, timezone

from ingestion.common.http import IngestionError, get_with_retry
from ingestion.common.storage import write_raw

BASE_URL = "https://www.hvakosterstrommen.no/api/v1/prices"
ZONES = {"NO1", "NO2", "NO3", "NO4", "NO5"}
SOURCE = "hvakosterstrommen"
DATASET = "day_ahead_prices"

log = logging.getLogger(__name__)


def build_url(day: date, zone: str) -> str:
    if zone not in ZONES:
        raise ValueError(f"unknown zone {zone!r}; expected one of {sorted(ZONES)}")
    return f"{BASE_URL}/{day:%Y}/{day:%m}-{day:%d}_{zone}.json"


def fetch_day(day: date, zone: str, session=None, user_agent=None, sleep=time.sleep):
    """Return the raw JSON bytes for one delivery day, or None if no prices are published."""
    ua = user_agent or os.environ.get("INGEST_USER_AGENT", "norway-energy-platform/0.1")
    resp = get_with_retry(
        build_url(day, zone), headers={"User-Agent": ua}, session=session, sleep=sleep
    )
    if resp.status_code == 404:
        log.info("no prices published for %s %s", zone, day)
        return None
    if resp.status_code != 200:
        raise IngestionError(f"unexpected HTTP {resp.status_code} for {zone} {day}")
    try:
        data = json.loads(resp.content)
    except ValueError as exc:
        raise IngestionError(f"response for {zone} {day} is not JSON") from exc
    if not isinstance(data, list) or not data:
        raise IngestionError(f"response for {zone} {day} is not a non-empty list")
    return resp.content


def run(zone, start: date, end: date, out_dir, session=None, user_agent=None, pause=0.5):
    """Fetch every day from start to end (inclusive). Returns the paths written."""
    written = []
    day = start
    while day <= end:
        payload = fetch_day(day, zone, session=session, user_agent=user_agent)
        if payload is not None:
            fetched_at = datetime.now(timezone.utc)
            written.append(
                write_raw(out_dir, SOURCE, DATASET, day, zone, payload, fetched_at=fetched_at)
            )
        day += timedelta(days=1)
        if pause and day <= end:
            time.sleep(pause)
    return written


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zone", default="NO2", choices=sorted(ZONES))
    parser.add_argument("--start", required=True, type=date.fromisoformat)
    parser.add_argument("--end", required=True, type=date.fromisoformat)
    parser.add_argument("--out", default="data/raw")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    paths = run(args.zone, args.start, args.end, args.out)
    print(f"wrote {len(paths)} files under {args.out}")


if __name__ == "__main__":
    main()
