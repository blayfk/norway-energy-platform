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
    return {
        "elementId": element,
        "value": value,
        "unit": unit,
        "qualityCode": quality,
        "timeOffset": "PT0H",
        "timeResolution": "PT1H",
        "timeSeriesId": 0,
    }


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


def generation_xml(series, root="GL_MarketDocument"):
    """An ENTSO-E generation document. Each series is a dict with psr, points (list of MW or
    None for a missing position), optional start, resolution, curve and consumption flag."""
    ns = "urn:iec62325.351:tc57wg16:451-6:generationloaddocument:3:0"
    parts = [f'<?xml version="1.0" encoding="utf-8"?><{root} xmlns="{ns}"><type>A75</type>']
    for number, item in enumerate(series, 1):
        resolution = item.get("resolution", "PT60M")
        minutes = {"PT60M": 60, "PT15M": 15}[resolution]
        start = item.get("start", "2026-12-13T23:00Z")
        from datetime import datetime, timedelta

        begin = datetime.fromisoformat(start.replace("Z", "+00:00"))
        end = (begin + timedelta(minutes=minutes * len(item["points"]))).strftime("%Y-%m-%dT%H:%MZ")
        domain = "outBiddingZone" if item.get("consumption") else "inBiddingZone"
        parts.append(
            f"<TimeSeries><mRID>{number}</mRID><businessType>A01</businessType>"
            f'<{domain}_Domain.mRID codingScheme="A01">10YNO-2--------T</{domain}_Domain.mRID>'
            f"<quantity_Measure_Unit.name>MAW</quantity_Measure_Unit.name>"
            f"<curveType>{item.get('curve', 'A01')}</curveType>"
            f"<MktPSRType><psrType>{item['psr']}</psrType></MktPSRType>"
            f"<Period><timeInterval><start>{start}</start><end>{end}</end></timeInterval>"
            f"<resolution>{resolution}</resolution>"
        )
        for position, value in enumerate(item["points"], 1):
            if value is not None:
                parts.append(
                    f"<Point><position>{position}</position><quantity>{value}</quantity></Point>"
                )
        parts.append("</Period></TimeSeries>")
    parts.append(f"</{root}>")
    return "".join(parts)


ACK_TIMEOUT = (
    '<?xml version="1.0" encoding="UTF-8"?><Acknowledgement_MarketDocument '
    'xmlns="urn:iec62325.351:tc57wg16:451-1:acknowledgementdocument:7:0"><mRID>x</mRID>'
    "<Reason><code>999</code><text>An unexpected error occurred: I/O error on POST request. "
    "Timeout deadline: 5000 MILLISECONDS</text></Reason></Acknowledgement_MarketDocument>"
)
ACK_NO_DATA = ACK_TIMEOUT.replace(
    "An unexpected error occurred: I/O error on POST request. Timeout deadline: 5000 MILLISECONDS",
    "No matching data found for Data item Actual generation per type",
).replace("<code>999</code>", "<code>999</code>")
ACK_BAD_PARAMETER = ACK_TIMEOUT.replace(
    "An unexpected error occurred: I/O error on POST request. Timeout deadline: 5000 MILLISECONDS",
    "The combination of ProcessType and DocumentType is not valid",
)
