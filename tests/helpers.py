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


def forecast_doc(updated_at="2026-12-12T14:30:45Z", temp=6.1):
    """A MET locationforecast compact document: 3 hourly steps, then one 6-hourly step."""

    def step(time, temperature, wind, with_hour=True):
        data = {
            "instant": {
                "details": {
                    "air_pressure_at_sea_level": 1002.1,
                    "air_temperature": temperature,
                    "cloud_area_fraction": 80.0,
                    "relative_humidity": 90.5,
                    "wind_from_direction": 230.0,
                    "wind_speed": wind,
                }
            },
            "next_6_hours": {"summary": {"symbol_code": "cloudy"}},
        }
        if with_hour:
            data["next_1_hours"] = {
                "summary": {"symbol_code": "lightrain"},
                "details": {"precipitation_amount": 0.4},
            }
        return {"time": time, "data": data}

    return json.dumps(
        {
            "type": "Feature",
            "properties": {
                "meta": {"updated_at": updated_at},
                "timeseries": [
                    step("2026-12-12T14:00:00Z", temp, 9.0),
                    step("2026-12-12T15:00:00Z", temp - 0.1, 9.4),
                    step("2026-12-12T16:00:00Z", temp - 0.3, 10.2),
                    step("2026-12-14T00:00:00Z", 4.2, 7.7, with_hour=False),
                ],
            },
        }
    )


def frost_obs(element, value, unit, quality=0):
    return {"elementId": element, "value": value, "unit": unit, "qualityCode": quality,
            "timeOffset": "PT0H", "timeResolution": "PT1H", "timeSeriesId": 0}


def frost_doc(items):
    """items: list of (source id, hour, [observations])."""
    return json.dumps(
        {
            "@type": "ObservationResponse",
            "data": [
                {
                    "sourceId": f"{source}:0",
                    "referenceTime": f"2026-12-01T{hour:02d}:00:00.000Z",
                    "observations": observations,
                }
                for source, hour, observations in items
            ],
        }
    )


def reservoir_record(week_end, area, fraction=0.5, prev=0.52, capacity=6.0, omr_type="EL"):
    """One NVE Magasinstatistikk record for the ISO week that ends on week_end (a Sunday)."""
    from datetime import date

    d = date.fromisoformat(week_end)
    iso = d.isocalendar()
    return {
        "dato_Id": week_end,
        "omrType": omr_type,
        "omrnr": area,
        "iso_aar": iso[0],
        "iso_uke": iso[1],
        "fyllingsgrad": fraction,
        "kapasitet_TWh": capacity,
        "fylling_TWh": fraction * capacity,
        "neste_Publiseringsdato": "0001-01-01T00:00:00",
        "fyllingsgrad_forrige_uke": prev,
        "endring_fyllingsgrad": fraction - prev,
    }
