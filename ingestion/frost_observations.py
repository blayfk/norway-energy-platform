"""Fetch hourly observations from MET's Frost API and store each response as a raw file.

Usage (from the repo root, with FROST_CLIENT_ID set in the environment):
    python -m ingestion.frost_observations --start 2026-11-01 --end 2026-12-01 --out data/raw

`--end` is exclusive. Leave both dates out for the daily default: the last three days, so late
corrections to recent hours are picked up. Reruns are safe because silver deduplicates.
"""

import argparse
import csv
import json
import logging
import os
import time
from datetime import date, datetime, timedelta, timezone

from ingestion.common.http import IngestionError, get_with_retry
from ingestion.common.storage import write_raw

API_URL = "https://frost.met.no/observations/v0.jsonld"
SOURCE = "frost"
DATASET = "observations"

# Instantaneous readings, plus the hourly precipitation total. Stations that lack an element
# (Utsira has no snow depth) simply return nothing for it.
ELEMENTS = [
    "air_temperature",
    "wind_speed",
    "wind_from_direction",
    "relative_humidity",
    "air_pressure_at_sea_level",
    "sum(precipitation_amount PT1H)",
    "surface_snow_thickness",
]

log = logging.getLogger(__name__)


def load_station_locations(path):
    """Active locations that have a Frost station id and an observation station."""
    with open(path, newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    return [
        row
        for row in rows
        if row["is_active"].strip().lower() == "true"
        and row["station_id"].strip()
        and row["location_type"] in ("station", "both")
    ]


def date_chunks(start: date, end: date, days=30):
    """Split [start, end) into consecutive windows of at most `days` days."""
    current = start
    while current < end:
        nxt = min(current + timedelta(days=days), end)
        yield current, nxt
        current = nxt


def fetch_chunk(station_id, start: date, end: date, client_id, session=None):
    """Raw JSON bytes for one station and window [start, end), or None if Frost has no data."""
    params = {
        "sources": station_id,
        "referencetime": f"{start:%Y-%m-%d}T00:00:00Z/{end:%Y-%m-%d}T00:00:00Z",
        "elements": ",".join(ELEMENTS),
        "timeresolutions": "PT1H",
    }
    resp = get_with_retry(API_URL, params=params, auth=(client_id, ""), session=session)
    if resp.status_code in (404, 412):
        log.info("%s: no observations for %s to %s", station_id, start, end)
        return None
    if resp.status_code != 200:
        raise IngestionError(f"Frost returned HTTP {resp.status_code} for {station_id}")
    try:
        doc = json.loads(resp.content)
    except ValueError as exc:
        raise IngestionError(f"Frost response for {station_id} is not JSON") from exc
    if not isinstance(doc.get("data"), list):
        raise IngestionError(f"Frost response for {station_id} has no data list")
    return resp.content


def run(
    locations_path,
    start: date,
    end: date,
    out_dir,
    session=None,
    client_id=None,
    chunk_days=30,
    pause=1.0,
    sleep=time.sleep,
    now=None,
):
    """Fetch every station and window. Returns the raw files written."""
    client_id = client_id or os.environ.get("FROST_CLIENT_ID")
    if not client_id:
        raise IngestionError("FROST_CLIENT_ID is not set")
    now = now or datetime.now(timezone.utc)
    written = []
    first = True
    for location in load_station_locations(locations_path):
        station_id = location["station_id"].strip()
        for chunk_start, chunk_end in date_chunks(start, end, chunk_days):
            if not first and pause:
                sleep(pause)
            first = False
            payload = fetch_chunk(station_id, chunk_start, chunk_end, client_id, session=session)
            if payload is None:
                continue
            prefix = f"{station_id}_{chunk_start:%Y%m%d}_{chunk_end:%Y%m%d}"
            written.append(
                write_raw(out_dir, SOURCE, DATASET, chunk_start, prefix, payload, fetched_at=now)
            )
    return written


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--locations", default="config/locations.csv")
    parser.add_argument("--out", default="data/raw")
    parser.add_argument("--start", type=date.fromisoformat)
    parser.add_argument("--end", type=date.fromisoformat)
    args = parser.parse_args()
    today = datetime.now(timezone.utc).date()
    start = args.start or today - timedelta(days=3)
    end = args.end or today + timedelta(days=1)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    paths = run(args.locations, start, end, args.out)
    print(f"wrote {len(paths)} files for {start} to {end} (end exclusive) under {args.out}")


if __name__ == "__main__":
    main()
