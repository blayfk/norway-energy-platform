"""HTTP helper with retries.

Never logs query parameters, because they may carry tokens.
"""

import logging
import time

import requests

log = logging.getLogger(__name__)

RETRY_STATUS = {429, 500, 502, 503, 504}


class IngestionError(RuntimeError):
    """A fetch failed in a way that retrying will not fix."""


class RetryExhaustedError(IngestionError):
    """Every attempt failed."""


def get_with_retry(
    url,
    *,
    params=None,
    headers=None,
    auth=None,
    session=None,
    max_attempts=5,
    base_delay=2.0,
    timeout=30,
    is_retryable=None,
    sleep=time.sleep,
):
    """GET with exponential backoff.

    Retries on connection errors, timeouts and the statuses in RETRY_STATUS.
    `is_retryable(response)` can add rules, for example ENTSO-E answering HTTP 400
    with a backend timeout message. Other responses are returned as they are, so
    the caller decides what a 404 or 401 means.
    """
    client = session or requests
    reason = "no attempt made"
    for attempt in range(1, max_attempts + 1):
        try:
            resp = client.get(url, params=params, headers=headers, auth=auth, timeout=timeout)
        except (requests.ConnectionError, requests.Timeout) as exc:
            reason = type(exc).__name__
        else:
            extra = is_retryable is not None and is_retryable(resp)
            server_error = resp.status_code in RETRY_STATUS or resp.status_code >= 500
            if not server_error and not extra:
                return resp
            reason = f"HTTP {resp.status_code}"
        log.warning("attempt %d/%d failed for %s: %s", attempt, max_attempts, url, reason)
        if attempt < max_attempts:
            sleep(base_delay * 2 ** (attempt - 1))
    raise RetryExhaustedError(f"{url} failed after {max_attempts} attempts (last: {reason})")
