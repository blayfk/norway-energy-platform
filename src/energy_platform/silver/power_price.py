"""Parse day-ahead price payloads into rows for silver.power_price."""

import json
from datetime import datetime, timezone

ALLOWED_MINUTES = {15, 60}


def parse_hvakosterstrommen(payload, zone):
    """Convert one hvakosterstrommen.no day file into silver rows.

    Prices arrive in EUR/kWh and are converted to EUR/MWh. Timestamps are converted to UTC.
    The resolution is derived from each interval, so hourly and 15-minute data both work.
    """
    items = json.loads(payload)
    rows = []
    for item in items:
        try:
            start = datetime.fromisoformat(item["time_start"]).astimezone(timezone.utc)
            end = datetime.fromisoformat(item["time_end"]).astimezone(timezone.utc)
            price_eur_kwh = item["EUR_per_kWh"]
        except KeyError as exc:
            raise ValueError(f"missing field {exc} in price record") from exc
        minutes = int((end - start).total_seconds() // 60)
        if minutes not in ALLOWED_MINUTES:
            raise ValueError(f"unsupported interval of {minutes} minutes at {item['time_start']}")
        rows.append(
            {
                "zone": zone,
                "interval_start": start,
                "interval_end": end,
                "resolution": f"PT{minutes}M",
                "price_eur_mwh": round(price_eur_kwh * 1000, 3),
            }
        )
    return rows
