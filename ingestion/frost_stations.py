"""Look up MET stations in Frost and write config/locations.csv.

Usage (from the repo root, with FROST_CLIENT_ID set in the environment):
    python -m ingestion.frost_stations --out config/locations.csv
"""

import argparse
import csv
import json
import os
import sys

from ingestion.common.http import IngestionError, get_with_retry

SOURCES_URL = "https://frost.met.no/sources/v0.jsonld"

# (location_id, display name, Frost station id). Station numbers come from MET's station
# pages on yr.no: Utsira fyr 47300, Lista fyr 42160, Hovden - Lundane 40880.
LOCATIONS = [
    ("no2_utsira", "Utsira", "SN47300"),
    ("no2_lista", "Lista", "SN42160"),
    ("no2_hovden", "Hovden", "SN40880"),
]

FIELDS = [
    "location_id",
    "location_name",
    "location_type",
    "latitude",
    "longitude",
    "elevation_m",
    "zone",
    "station_id",
    "weight",
    "is_active",
]


def fetch_sources(station_ids, client_id, session=None):
    """Ask Frost for the given stations. Frost uses the client ID as the user name."""
    resp = get_with_retry(
        SOURCES_URL,
        params={"ids": ",".join(station_ids)},
        auth=(client_id, ""),
        session=session,
    )
    if resp.status_code != 200:
        raise IngestionError(f"Frost returned HTTP {resp.status_code}")
    return json.loads(resp.content)


def build_rows(payload, locations=LOCATIONS, zone="NO2"):
    """Turn a Frost sources response into rows matching gold.dim_location."""
    by_id = {item["id"]: item for item in payload.get("data", [])}
    rows = []
    for location_id, name, station_id in locations:
        item = by_id.get(station_id)
        if item is None:
            raise ValueError(f"Frost did not return station {station_id}")
        try:
            lon, lat = item["geometry"]["coordinates"][:2]
        except (KeyError, TypeError) as exc:
            raise ValueError(f"no coordinates for station {station_id}") from exc
        masl = item.get("masl")
        rows.append(
            {
                "location_id": location_id,
                "location_name": name,
                "location_type": "both",
                # MET asks for at most 4 decimals in forecast requests
                "latitude": round(lat, 4),
                "longitude": round(lon, 4),
                "elevation_m": "" if masl is None else round(masl),
                "zone": zone,
                "station_id": station_id,
                "weight": 1.0,
                "is_active": "true",
            }
        )
    return rows


def write_csv(rows, path):
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="config/locations.csv")
    args = parser.parse_args()
    client_id = os.environ.get("FROST_CLIENT_ID")
    if not client_id:
        sys.exit("FROST_CLIENT_ID is not set")
    payload = fetch_sources([station for _, _, station in LOCATIONS], client_id)
    rows = build_rows(payload)
    write_csv(rows, args.out)
    for row in rows:
        print(row)
    print(f"wrote {len(rows)} rows to {args.out}")


if __name__ == "__main__":
    main()
