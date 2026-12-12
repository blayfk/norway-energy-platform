"""Reference parser: MET locationforecast compact JSON -> silver.met_forecast_hourly rows."""

import json
from datetime import datetime, timedelta, timezone


def _utc(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(timezone.utc)


def parse_forecast(payload, location_id):
    """One row per time step in the forecast.

    issued_at comes from the response's own update time, not the fetch time. lead_hours counts
    whole hours from the hour of issue to the valid time. Later time steps are 6-hourly and carry
    no next_1_hours block, so their precipitation and symbol are null. Nothing is padded.
    """
    try:
        doc = json.loads(payload)
        props = doc["properties"]
        issued_at = _utc(props["meta"]["updated_at"])
        series = props["timeseries"]
    except (ValueError, KeyError, TypeError) as exc:
        raise ValueError("not a MET locationforecast document") from exc

    issued_hour = issued_at.replace(minute=0, second=0, microsecond=0)
    rows = []
    for step in series:
        valid_at = _utc(step["time"])
        data = step["data"]
        details = data["instant"]["details"]
        next_1 = data.get("next_1_hours") or {}
        rows.append(
            {
                "location_id": location_id,
                "issued_at": issued_at,
                "valid_at": valid_at,
                "lead_hours": (valid_at - issued_hour) // timedelta(hours=1),
                "temp_c": details.get("air_temperature"),
                "wind_speed_ms": details.get("wind_speed"),
                "wind_from_deg": details.get("wind_from_direction"),
                "cloud_cover_pct": details.get("cloud_area_fraction"),
                "humidity_pct": details.get("relative_humidity"),
                "pressure_hpa": details.get("air_pressure_at_sea_level"),
                "precip_1h_mm": (next_1.get("details") or {}).get("precipitation_amount"),
                "symbol_code": (next_1.get("summary") or {}).get("symbol_code"),
            }
        )
    return rows
