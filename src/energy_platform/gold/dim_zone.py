"""Load config/zones.csv into rows for gold.dim_zone, with validation."""

import csv

COLUMNS = ["zone", "zone_name", "eic_code", "nve_area_id"]
EXPECTED_ZONES = ["NO1", "NO2", "NO3", "NO4", "NO5"]


def read_zones(path):
    with open(path, newline="", encoding="utf-8") as handle:
        raw = list(csv.DictReader(handle))
    rows = []
    for record in raw:
        zone = record["zone"].strip()
        try:
            row = {
                "zone": zone,
                "zone_name": record["zone_name"].strip(),
                "eic_code": record["eic_code"].strip(),
                "nve_area_id": int(record["nve_area_id"]),
            }
        except (KeyError, ValueError) as exc:
            raise ValueError(f"bad row for zone {zone!r}: {exc}") from exc
        if not row["zone_name"] or len(row["eic_code"]) != 16:
            raise ValueError(f"{zone}: needs a name and a 16-character EIC code")
        rows.append(row)
    if sorted(r["zone"] for r in rows) != EXPECTED_ZONES:
        raise ValueError(f"expected exactly the zones {EXPECTED_ZONES}")
    if len({r["nve_area_id"] for r in rows}) != len(rows):
        raise ValueError("nve_area_id values must be unique")
    return rows


def build_dim_zone_merge(target, source):
    values = [c for c in COLUMNS if c != "zone"]
    unchanged = " AND ".join(f"t.{c} <=> s.{c}" for c in values)
    sets = ",\n    ".join(f"{c} = s.{c}" for c in values)
    return (
        f"MERGE INTO {target} AS t\nUSING {source} AS s\n  ON t.zone = s.zone\n"
        f"WHEN MATCHED AND NOT ({unchanged})\n  THEN UPDATE SET\n    {sets}\n"
        f"WHEN NOT MATCHED THEN INSERT ({', '.join(COLUMNS)})\n"
        f"  VALUES ({', '.join('s.' + c for c in COLUMNS)})"
    )
