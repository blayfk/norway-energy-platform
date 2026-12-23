"""Fetch ENTSO-E Transparency Platform documents and store each response as a raw file.

Currently used for actual generation per production type (document type A75), one request per
Oslo calendar day. Usage (from the repo root, with ENTSOE_TOKEN set in the environment):
    python -m ingestion.entsoe --zone NO2 --start 2026-12-01 --end 2026-12-14 --out data/raw

`--end` is exclusive. Leave both dates out for the daily default: the last three days.

ENTSO-E reports some errors as HTTP 400 with an acknowledgement document. A backend timeout
(seen in December 2026) is retried; "no matching data" means nothing to store; any other
reason is an error carrying ENTSO-E's own text.
"""

import argparse
import csv
import logging
import os
import time
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone

from energy_platform.utils.time import entsoe_period, local_day_window_utc
from ingestion.common.http import IngestionError, get_with_retry
from ingestion.common.storage import write_raw

API_URL = "https://web-api.tp.entsoe.eu/api"
SOURCE = "entsoe"
GENERATION_DATASET = "generation_per_type"

log = logging.getLogger(__name__)


def _local(tag):
    return tag.rsplit("}", 1)[-1]


def ack_reason(content):
    """(code, text) if the content is an acknowledgement document, otherwise None."""
    try:
        root = ET.fromstring(content)
    except ET.ParseError:
        return None
    if _local(root.tag) != "Acknowledgement_MarketDocument":
        return None
    code = text = None
    for reason in (c for c in root if _local(c.tag) == "Reason"):
        for child in reason:
            if _local(child.tag) == "code":
                code = (child.text or "").strip()
            elif _local(child.tag) == "text":
                text = (child.text or "").strip()
    return code, text or ""


def is_backend_timeout(resp):
    """True for the transient errors ENTSO-E reports as HTTP 400 with a timeout message."""
    if resp.status_code == 200:
        return False
    reason = ack_reason(resp.content)
    if reason is None:
        return False
    text = reason[1].lower()
    return "timeout" in text or "unexpected error" in text


def zone_eic_codes(path):
    with open(path, newline="", encoding="utf-8") as handle:
        return {r["zone"]: r["eic_code"] for r in csv.DictReader(handle)}


def fetch_window(document_type, params, start, end, token, session=None, sleep=time.sleep):
    """Raw XML bytes for one UTC window, or None if ENTSO-E has no data for it."""
    query = {
        "securityToken": token,
        "documentType": document_type,
        "periodStart": entsoe_period(start),
        "periodEnd": entsoe_period(end),
        **params,
    }
    resp = get_with_retry(
        API_URL,
        params=query,
        session=session,
        is_retryable=is_backend_timeout,
        max_attempts=6,
        base_delay=5.0,
        timeout=120,
        sleep=sleep,
    )
    reason = ack_reason(resp.content)
    if resp.status_code == 200 and reason is None:
        return resp.content
    if reason is not None:
        if "no matching data" in reason[1].lower():
            return None
        raise IngestionError(f"ENTSO-E answered: {reason[1] or reason[0]}")
    body = resp.content.decode("utf-8", errors="replace").replace(token, "***")[:200]
    raise IngestionError(f"ENTSO-E returned HTTP {resp.status_code}: {body!r}")


def fetch_generation_day(zone, eic, day: date, token, session=None, sleep=time.sleep):
    start, end = local_day_window_utc(day)
    params = {"processType": "A16", "in_Domain": eic}
    return fetch_window("A75", params, start, end, token, session=session, sleep=sleep)


def run(
    zone,
    start: date,
    end: date,
    out_dir,
    zones_path="config/zones.csv",
    token=None,
    session=None,
    pause=0.5,
    sleep=time.sleep,
    now=None,
):
    """Fetch generation for every Oslo day in [start, end). Returns the raw files written."""
    token = token or os.environ.get("ENTSOE_TOKEN")
    if not token:
        raise IngestionError("ENTSOE_TOKEN is not set")
    eic = zone_eic_codes(zones_path).get(zone)
    if not eic:
        raise IngestionError(f"zone {zone!r} is not in {zones_path}")
    now = now or datetime.now(timezone.utc)
    written = []
    day = start
    while day < end:
        payload = fetch_generation_day(zone, eic, day, token, session=session, sleep=sleep)
        if payload is None:
            log.info("%s: no generation data for %s", zone, day)
        else:
            written.append(
                write_raw(
                    out_dir,
                    SOURCE,
                    GENERATION_DATASET,
                    day,
                    zone,
                    payload,
                    fetched_at=now,
                    ext="xml",
                )
            )
        day += timedelta(days=1)
        if pause and day < end:
            sleep(pause)
    return written


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zone", default="NO2")
    parser.add_argument("--zones", default="config/zones.csv")
    parser.add_argument("--out", default="data/raw")
    parser.add_argument("--start", type=date.fromisoformat)
    parser.add_argument("--end", type=date.fromisoformat)
    args = parser.parse_args()
    today = datetime.now(timezone.utc).date()
    start = args.start or today - timedelta(days=3)
    end = args.end or today + timedelta(days=1)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    paths = run(args.zone, start, end, args.out, zones_path=args.zones)
    print(f"wrote {len(paths)} files for {args.zone}, {start} to {end} (end exclusive)")


if __name__ == "__main__":
    main()
