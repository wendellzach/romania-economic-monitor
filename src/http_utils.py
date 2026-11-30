"""HTTP retrieval with timeouts, retries, exponential backoff and rate-limit handling."""
from __future__ import annotations

import logging
import time
from typing import Callable

import requests

from config import USER_AGENT

log = logging.getLogger(__name__)

RETRYABLE_STATUS = {429, 500, 502, 503, 504}
MAX_RETRY_AFTER_SECONDS = 120


class FetchError(RuntimeError):
    """Raised when a source could not be retrieved."""


def get_with_retry(
    url: str,
    params: dict | None = None,
    *,
    timeout: float = 60,
    max_attempts: int = 4,
    backoff_seconds: float = 2.0,
    session: requests.Session | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> requests.Response:
    """GET ``url``; retry on network errors, HTTP 429 and 5xx with exponential backoff.

    Client errors other than 429 (e.g. 400/404 for an invalid filter) are not retried,
    because repeating them cannot succeed. ``Retry-After`` headers are honoured (capped).
    """
    getter = session.get if session is not None else requests.get
    last_error = "no attempt made"
    for attempt in range(1, max_attempts + 1):
        retry_after: float | None = None
        try:
            resp = getter(url, params=params, timeout=timeout, headers={"User-Agent": USER_AGENT})
        except (requests.ConnectionError, requests.Timeout) as exc:
            last_error = f"{type(exc).__name__}: {exc}"
        else:
            if resp.status_code == 200:
                return resp
            last_error = f"HTTP {resp.status_code}: {resp.text[:300].strip()}"
            if resp.status_code not in RETRYABLE_STATUS:
                raise FetchError(f"{url} -> {last_error}")
            header = resp.headers.get("Retry-After") if resp.headers else None
            if header and header.strip().isdigit():
                retry_after = min(float(header), MAX_RETRY_AFTER_SECONDS)
        if attempt < max_attempts:
            delay = backoff_seconds * 2 ** (attempt - 1)
            if retry_after is not None:
                delay = max(delay, retry_after)
            log.warning("Attempt %d/%d for %s failed (%s); retrying in %.1fs",
                        attempt, max_attempts, url, last_error, delay)
            sleep(delay)
    raise FetchError(f"{url} -> failed after {max_attempts} attempts: {last_error}")
