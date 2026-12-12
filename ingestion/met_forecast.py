"""Fetch MET locationforecast for every active location and store each run as a raw file.

Usage (from the repo root, with MET_USER_AGENT set in the environment):
    python -m ingestion.met_forecast --out data/raw

MET's terms: identify yourself in the User-Agent, do not request again before the Expires
time, and send If-Modified-Since. This module does all three, keeping its memory of the last
response per location in a small state file.
"""

import argparse
import csv
import json
import logging
import os
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

from ingestion.common.http import IngestionError, get_with_retry
from ingestion.common.storage import write_file, write_raw

API_URL = "https://api.met.no/weatherapi/locationforecast/2.0/compact"
SOURCE = "met"
DATASET = "locationforecast"

log = logging.getLogger(__name__)


def load_locations(path):
    """Active locations that have a forecast point (location_type forecast_point or both)."""
    with open(path, newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    return [
        row
        for row in rows
        if row["is_active"].strip().lower() == "true"
        and row["location_type"] in ("forecast_point", "both")
    ]


def request_params(location):
    """lat and lon with 4 decimals, plus the station altitude when known."""
    params = {
        "lat": f"{float(location['latitude']):.4f}",
        "lon": f"{float(location['longitude']):.4f}",
    }
    if location.get("elevation_m"):
        params["altitude"] = str(int(float(location["elevation_m"])))
    return params


def load_state(path):
    path = Path(path)
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text())
    except ValueError:
        log.warning("state file %s is unreadable; starting fresh", path)
        return {}


def save_state(path, state):
    write_file(path, json.dumps(state, indent=2, sort_keys=True).encode())


def _parse_http_date(text):
    if not text:
        return None
    try:
        return parsedate_to_datetime(text)
    except (TypeError, ValueError):
        return None


def _check_payload(content, location_id):
    try:
        doc = json.loads(content)
        series = doc["properties"]["timeseries"]
    except (ValueError, KeyError, TypeError) as exc:
        raise IngestionError(f"MET response for {location_id} is not a forecast document") from exc
    if not series:
        raise IngestionError(f"MET response for {location_id} has an empty time series")


def fetch_location(location, entry, *, session, user_agent, now):
    """Fetch one location's forecast if MET's caching rules allow it.

    Returns (payload or None, new state entry). None means nothing new: either the previous
    response has not expired yet, or MET answered 304 Not Modified.
    """
    expires = _parse_http_date(entry.get("expires"))
    if expires is not None and expires > now:
        log.info("%s: previous response not expired yet", location["location_id"])
        return None, entry
    headers = {"User-Agent": user_agent}
    if entry.get("last_modified"):
        headers["If-Modified-Since"] = entry["last_modified"]
    resp = get_with_retry(
        API_URL, params=request_params(location), headers=headers, session=session
    )
    new_entry = {
        "last_modified": resp.headers.get("Last-Modified") or entry.get("last_modified"),
        "expires": resp.headers.get("Expires") or entry.get("expires"),
    }
    if resp.status_code == 304:
        return None, new_entry
    if resp.status_code != 200:
        raise IngestionError(f"MET returned HTTP {resp.status_code} for {location['location_id']}")
    _check_payload(resp.content, location["location_id"])
    return resp.content, new_entry


def run(
    locations_path,
    out_dir,
    state_path,
    session=None,
    user_agent=None,
    now=None,
    pause=1.0,
    sleep=time.sleep,
):
    """Fetch every active location once. Returns the raw files written."""
    ua = user_agent or os.environ.get("MET_USER_AGENT")
    if not ua:
        raise IngestionError(
            "MET_USER_AGENT is not set. MET requires a User-Agent that names your app and a "
            "contact, for example 'norway-energy-platform/0.1 you@example.com'."
        )
    now = now or datetime.now(timezone.utc)
    locations = load_locations(locations_path)
    state = load_state(state_path)
    written = []
    for index, location in enumerate(locations):
        location_id = location["location_id"]
        payload, entry = fetch_location(
            location, state.get(location_id, {}), session=session, user_agent=ua, now=now
        )
        state[location_id] = entry
        if payload is not None:
            written.append(
                write_raw(out_dir, SOURCE, DATASET, now.date(), location_id, payload, fetched_at=now)
            )
        save_state(state_path, state)  # keep progress even if a later location fails
        if pause and index < len(locations) - 1:
            sleep(pause)
    return written


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--locations", default="config/locations.csv")
    parser.add_argument("--out", default="data/raw")
    parser.add_argument("--state", default="data/state/met_forecast_state.json")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    paths = run(args.locations, args.out, args.state)
    print(f"wrote {len(paths)} new forecast files under {args.out}")


if __name__ == "__main__":
    main()
