"""Fetch NVE's weekly reservoir statistics (Magasinstatistikk) and store changed responses.

The endpoint returns the whole history for all areas on every call, and the rows are not in a
stable order. To avoid storing a multi-megabyte copy every day, a response is only written when
its content differs from the last stored one (compared in a canonical, sorted form).

Usage (from the repo root):
    python -m ingestion.nve_reservoir --out data/raw
"""

import argparse
import hashlib
import json
import logging
import os
from datetime import datetime, timezone

from ingestion.common.http import IngestionError, get_with_retry
from ingestion.common.state import load_state, save_state
from ingestion.common.storage import write_raw

DEFAULT_URL = "https://biapi.nve.no/magasinstatistikk/api/Magasinstatistikk/HentOffentligData"
SOURCE = "nve"
DATASET = "magasinstatistikk"
REQUIRED_FIELDS = ("dato_Id", "omrType", "omrnr", "fyllingsgrad")

log = logging.getLogger(__name__)


def fetch(url=DEFAULT_URL, session=None, user_agent=None):
    """Raw response bytes, checked to be a non-empty list of reservoir records."""
    ua = user_agent or os.environ.get("INGEST_USER_AGENT", "norway-energy-platform/0.1")
    resp = get_with_retry(
        url, headers={"User-Agent": ua, "Accept": "application/json"}, session=session, timeout=120
    )
    if resp.status_code != 200:
        raise IngestionError(f"NVE returned HTTP {resp.status_code}; check the endpoint URL")
    rows = _rows(resp.content)
    return resp.content, rows


def _rows(content):
    try:
        rows = json.loads(content)
    except ValueError as exc:
        raise IngestionError("NVE response is not JSON") from exc
    if not isinstance(rows, list) or not rows:
        raise IngestionError("NVE response is not a non-empty list")
    if not all(field in rows[0] for field in REQUIRED_FIELDS):
        raise IngestionError(f"NVE records lack the expected fields {REQUIRED_FIELDS}")
    return rows


def canonical_digest(rows):
    """Hash that ignores row order."""
    ordered = sorted(
        rows, key=lambda r: (str(r.get("omrType")), r.get("omrnr") or 0, str(r.get("dato_Id")))
    )
    text = json.dumps(ordered, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode()).hexdigest()


def run(out_dir, state_path, url=DEFAULT_URL, session=None, user_agent=None, now=None):
    """Fetch once. Returns the list of files written (empty if nothing changed)."""
    now = now or datetime.now(timezone.utc)
    content, rows = fetch(url, session=session, user_agent=user_agent)
    digest = canonical_digest(rows)
    state = load_state(state_path)
    if state.get("sha256") == digest:
        log.info("reservoir data unchanged since %s", state.get("fetched_at"))
        return []
    path = write_raw(out_dir, SOURCE, DATASET, now.date(), "reservoir", content, fetched_at=now)
    save_state(state_path, {"sha256": digest, "fetched_at": now.isoformat(), "path": str(path)})
    return [path]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--out", default="data/raw")
    parser.add_argument("--state", default="data/state/nve_reservoir_state.json")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    paths = run(args.out, args.state, url=args.url)
    print(f"wrote {len(paths)} new reservoir files under {args.out}")


if __name__ == "__main__":
    main()
