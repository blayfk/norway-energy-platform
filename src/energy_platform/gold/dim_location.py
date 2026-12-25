"""Load config/locations.csv into rows for gold.dim_location, with validation."""

import csv

ZONES = {"NO1", "NO2", "NO3", "NO4", "NO5"}
LOCATION_TYPES = {"forecast_point", "station", "both"}
COLUMNS = [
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


def read_locations(path):
    """Typed rows from the CSV. Raises ValueError with the location id on any bad row."""
    with open(path, newline="", encoding="utf-8") as handle:
        raw = list(csv.DictReader(handle))
    rows, seen = [], set()
    for record in raw:
        location_id = record["location_id"].strip()
        try:
            row = {
                "location_id": location_id,
                "location_name": record["location_name"].strip(),
                "location_type": record["location_type"].strip(),
                "latitude": float(record["latitude"]),
                "longitude": float(record["longitude"]),
                "elevation_m": int(float(record["elevation_m"]))
                if record["elevation_m"].strip()
                else None,
                "zone": record["zone"].strip(),
                "station_id": record["station_id"].strip() or None,
                "weight": float(record["weight"]),
                "is_active": record["is_active"].strip().lower() == "true",
            }
        except (KeyError, ValueError) as exc:
            raise ValueError(f"bad row for location {location_id!r}: {exc}") from exc
        if not location_id or location_id in seen:
            raise ValueError(f"missing or duplicate location_id {location_id!r}")
        if row["zone"] not in ZONES:
            raise ValueError(f"{location_id}: unknown zone {row['zone']!r}")
        if row["location_type"] not in LOCATION_TYPES:
            raise ValueError(f"{location_id}: unknown location_type {row['location_type']!r}")
        if row["weight"] <= 0:
            raise ValueError(f"{location_id}: weight must be above 0")
        if not (-90 <= row["latitude"] <= 90 and -180 <= row["longitude"] <= 180):
            raise ValueError(f"{location_id}: coordinates out of range")
        if row["location_type"] in ("station", "both") and not row["station_id"]:
            raise ValueError(f"{location_id}: a station location needs a station_id")
        seen.add(location_id)
        rows.append(row)
    return rows


def build_dim_location_merge(target, source):
    """Upsert the CSV into the dimension. Locations missing from the CSV are deactivated."""
    on = "t.location_id = s.location_id"
    values = [c for c in COLUMNS if c != "location_id"]
    unchanged = " AND ".join(f"t.{c} <=> s.{c}" for c in values)
    sets = ",\n    ".join(f"{c} = s.{c}" for c in values)
    insert_columns = ", ".join(COLUMNS + ["_updated_at"])
    insert_values = ", ".join([f"s.{c}" for c in COLUMNS] + ["current_timestamp()"])
    return (
        f"MERGE INTO {target} AS t\nUSING {source} AS s\n  ON {on}\n"
        f"WHEN MATCHED AND NOT ({unchanged})\n"
        f"  THEN UPDATE SET\n    {sets},\n    _updated_at = current_timestamp()\n"
        f"WHEN NOT MATCHED THEN INSERT ({insert_columns})\n  VALUES ({insert_values})\n"
        f"WHEN NOT MATCHED BY SOURCE AND t.is_active\n"
        f"  THEN UPDATE SET is_active = false, _updated_at = current_timestamp()"
    )
