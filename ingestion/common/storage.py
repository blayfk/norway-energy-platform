"""Write raw API responses unchanged, with a predictable path."""

from datetime import date, datetime, timezone
from pathlib import Path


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


def write_raw(
    base_dir,
    source,
    dataset,
    delivery_date: date,
    name_prefix,
    payload: bytes,
    fetched_at: datetime | None = None,
    ext="json",
):
    """Store payload as received. Every fetch gets its own file; nothing is overwritten."""
    fetched_at = fetched_at or datetime.now(timezone.utc)
    path = raw_path(base_dir, source, dataset, delivery_date, name_prefix, fetched_at, ext)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)
    return path
