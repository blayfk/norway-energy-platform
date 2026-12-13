"""Reference parser: Frost observation JSON -> silver.met_observation_hourly rows."""

import json
from datetime import datetime, timezone

# Frost element id -> (silver column, accepted units)
ELEMENTS = {
    "air_temperature": ("temp_c", {"degC"}),
    "wind_speed": ("wind_speed_ms", {"m/s"}),
    "wind_from_direction": ("wind_from_deg", {"degrees"}),
    "relative_humidity": ("humidity_pct", {"percent", "%"}),
    "air_pressure_at_sea_level": ("pressure_hpa", {"hPa"}),
    "sum(precipitation_amount PT1H)": ("precip_1h_mm", {"mm"}),
    "surface_snow_thickness": ("snow_depth_cm", {"cm"}),
}
VALUE_COLUMNS = [column for column, _ in ELEMENTS.values()]
_NO_QUALITY = 99

# Frost documents surface_snow_thickness = -1 as "no snow". We store that as a depth of 0 cm.
NO_SNOW_CODE = -1


def _utc(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(timezone.utc)


def parse_observations(payload):
    """One row per station and hour, with a column for each element Frost returned.

    Elements a station does not report stay None. If Frost returns several readings of one
    element for the same hour, the one with the lowest (best) quality code wins. A row's
    quality_code is the worst code among the elements it holds, or None if none had a code.
    A reading in an unexpected unit is an error, not a silent conversion. Frost's snow-depth
    code -1 ("no snow") becomes 0 cm; any other negative snow depth is an error.
    """
    try:
        items = json.loads(payload)["data"]
    except (ValueError, KeyError, TypeError) as exc:
        raise ValueError("not a Frost observation document") from exc

    rows = {}
    best_rank = {}
    for item in items:
        station_id = item["sourceId"].split(":")[0]
        observed_at = _utc(item["referenceTime"])
        key = (station_id, observed_at)
        row = rows.setdefault(
            key,
            {
                "station_id": station_id,
                "observed_at": observed_at,
                **{column: None for column in VALUE_COLUMNS},
                "quality_code": None,
            },
        )
        for obs in item.get("observations", []):
            mapping = ELEMENTS.get(obs.get("elementId"))
            if mapping is None:
                continue
            column, units = mapping
            unit = obs.get("unit")
            if unit not in units:
                raise ValueError(
                    f"unexpected unit {unit!r} for {obs['elementId']} (expected one of {sorted(units)})"
                )
            value = obs.get("value")
            if column == "snow_depth_cm" and value is not None and value < 0:
                if value != NO_SNOW_CODE:
                    raise ValueError(f"unexpected negative snow depth {value}")
                value = 0.0
            quality = obs.get("qualityCode")
            rank = _NO_QUALITY if quality is None else quality
            if (key, column) in best_rank and best_rank[(key, column)] <= rank:
                continue
            best_rank[(key, column)] = rank
            row[column] = value

    for key, row in rows.items():
        ranks = [r for (k, _), r in best_rank.items() if k == key and r != _NO_QUALITY]
        row["quality_code"] = max(ranks) if ranks else None
    return [rows[key] for key in sorted(rows)]
