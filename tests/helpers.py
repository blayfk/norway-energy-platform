import json
from datetime import timedelta

from energy_platform.utils.time import OSLO, local_day_window_utc


def payload_for_local_day(day, step_minutes, price_eur_kwh=0.1):
    """A hvakosterstrommen-style JSON payload covering one Oslo calendar day."""
    start, end = local_day_window_utc(day)
    items, t = [], start
    while t < end:
        nxt = t + timedelta(minutes=step_minutes)
        items.append(
            {
                "NOK_per_kWh": price_eur_kwh * 10,
                "EUR_per_kWh": price_eur_kwh,
                "EXR": 10.0,
                "time_start": t.astimezone(OSLO).isoformat(),
                "time_end": nxt.astimezone(OSLO).isoformat(),
            }
        )
        t = nxt
    return json.dumps(items)
