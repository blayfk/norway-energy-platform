"""Write raw API responses unchanged, with a predictable path."""

import logging
import time
from datetime import date, datetime, timezone
from pathlib import Path

log = logging.getLogger(__name__)


def raw_path(base_dir, source, dataset, delivery_date, name_prefix, fetched_at, ext="json"):
    """<base>/<source>/<dataset>/<yyyy>/<mm>/<dd>/<name_prefix>_<fetch timestamp UTC>.<ext>"""
    stamp = fetched_at.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return (
        Path(base_dir)
        / source
        / dataset
        / f"{delivery_date:%Y}"
        / f"{delivery_date:%m}"
        / f"{delivery_date:%d}"
        / f"{name_prefix}_{stamp}.{ext}"
    )


def write_file(path, payload: bytes, attempts=5, sleep=time.sleep):
    """Write bytes to path, creating folders. Retries on OSError.

    Network-backed storage such as Databricks Volumes can fail briefly
    (for example Errno 126, key not available).
    """
    path = Path(path)
    for attempt in range(1, attempts + 1):
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(payload)
            return path
        except OSError as exc:
            log.warning("write attempt %d/%d failed for %s: %s", attempt, attempts, path, exc)
            if attempt == attempts:
                raise
            sleep(2 * attempt)


def write_raw(
    base_dir,
    source,
    dataset,
    delivery_date: date,
    name_prefix,
    payload: bytes,
    fetched_at: datetime | None = None,
    ext="json",
    attempts=5,
    sleep=time.sleep,
):
    """Store payload as received. Every fetch gets its own file; nothing is overwritten."""
    fetched_at = fetched_at or datetime.now(timezone.utc)
    path = raw_path(base_dir, source, dataset, delivery_date, name_prefix, fetched_at, ext)
    return write_file(path, payload, attempts=attempts, sleep=sleep)
