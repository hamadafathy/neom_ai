"""A thin HTTP client with retries/backoff shared by cloud providers.

Uses ``requests`` when available. All provider modules go through here so retry
and timeout behaviour is consistent and testable.
"""

from __future__ import annotations

import time
from typing import Any, Dict, Optional

from content_studio.utils.logging import get_logger

log = get_logger("http")


class HttpError(RuntimeError):
    """Raised when an HTTP request ultimately fails."""

    def __init__(self, message: str, status: Optional[int] = None, body: str = ""):
        super().__init__(message)
        self.status = status
        self.body = body


def _requests():
    try:
        import requests  # noqa: WPS433 (local import keeps requests optional)

        return requests
    except Exception as exc:  # pragma: no cover
        raise HttpError(
            "The 'requests' package is required for network calls. "
            "Install it with: pip install requests"
        ) from exc


def request_json(
    method: str,
    url: str,
    *,
    headers: Optional[Dict[str, str]] = None,
    json_body: Optional[Dict[str, Any]] = None,
    data: Optional[Any] = None,
    files: Optional[Any] = None,
    timeout: int = 180,
    max_retries: int = 4,
    retry_on: tuple = (429, 500, 502, 503, 504),
) -> Dict[str, Any]:
    """Perform a request and return parsed JSON, retrying transient failures."""

    requests = _requests()
    attempt = 0
    last_exc: Optional[Exception] = None

    while attempt <= max_retries:
        try:
            resp = requests.request(
                method,
                url,
                headers=headers,
                json=json_body,
                data=data,
                files=files,
                timeout=timeout,
            )
            if resp.status_code in retry_on:
                raise HttpError(
                    f"Retryable status {resp.status_code}",
                    status=resp.status_code,
                    body=resp.text[:2000],
                )
            if resp.status_code >= 400:
                raise HttpError(
                    f"{method} {url} failed with {resp.status_code}",
                    status=resp.status_code,
                    body=resp.text[:2000],
                )
            if not resp.content:
                return {}
            return resp.json()
        except HttpError as exc:
            last_exc = exc
            # Non-retryable client errors (4xx other than 429) fail immediately.
            if exc.status is not None and exc.status not in retry_on:
                raise
        except Exception as exc:  # network errors, JSON decode, etc.
            last_exc = exc

        attempt += 1
        if attempt > max_retries:
            break
        backoff = 2 ** attempt
        log.warning("Request to %s failed (attempt %s), retrying in %ss", url, attempt, backoff)
        time.sleep(backoff)

    raise HttpError(f"Request to {url} failed after {max_retries} retries: {last_exc}")


def request_bytes(
    method: str,
    url: str,
    *,
    headers: Optional[Dict[str, str]] = None,
    json_body: Optional[Dict[str, Any]] = None,
    timeout: int = 180,
    max_retries: int = 4,
) -> bytes:
    """Like :func:`request_json` but returns the raw response body."""

    requests = _requests()
    attempt = 0
    last_exc: Optional[Exception] = None

    while attempt <= max_retries:
        try:
            resp = requests.request(
                method, url, headers=headers, json=json_body, timeout=timeout
            )
            if resp.status_code >= 400:
                raise HttpError(
                    f"{method} {url} failed with {resp.status_code}",
                    status=resp.status_code,
                    body=resp.text[:1000],
                )
            return resp.content
        except Exception as exc:  # pragma: no cover - exercised via providers
            last_exc = exc
            attempt += 1
            if attempt > max_retries:
                break
            time.sleep(2 ** attempt)

    raise HttpError(f"Request to {url} failed after {max_retries} retries: {last_exc}")
