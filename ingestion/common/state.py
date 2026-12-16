"""Small JSON state files, for example the caching state of a fetcher."""

import json
import logging
from pathlib import Path

from ingestion.common.storage import write_file

log = logging.getLogger(__name__)


def load_state(path):
    path = Path(path)
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text())
    except ValueError:
        log.warning("state file %s is unreadable; starting fresh", path)
        return {}


def save_state(path, state):
    write_file(path, json.dumps(state, indent=2, sort_keys=True).encode())
