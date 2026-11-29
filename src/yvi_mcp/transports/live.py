"""Live HTTPS transport to the YouTube Data API v3 (docs/contracts.md B6; IR-17, IR-18).

- Public reads add ``key=<YVI_API_KEY>``; user-scoped calls (mine=, myRating=, inserts) send
  ``Authorization: Bearer <token>`` from ``credentials.access_token(level)`` (the token manager, Day 4).
- Timeouts: connect 10 s, total 30 s. TLS verification stays on (httpx default).
- Retries ``backendError``, HTTP 5xx, 429 and rate limits up to 3 times (0.5 s x 2^n + up to 0.25 s jitter).
  ``quotaExceeded`` is never retried.
- Errors never include the URL, query string or headers, so the key and token cannot leak.
- httpx logs every request URL (with ``key=``) at INFO, and the MCP SDK sends root logs to stderr, which
  clients save to files. ``redact_http_logs`` masks secrets on the HTTP libraries' own loggers (NFR-SEC-1).
"""

# Owner: PK, Day 3

from __future__ import annotations

import logging
import random
import time
from collections.abc import Callable
from typing import Protocol

import httpx

from yvi_mcp.config import Settings
from yvi_mcp.errors import ErrorCode, YviError
from yvi_mcp.logging_setup import RedactFilter
from yvi_mcp.providers.base import ApiCall
from yvi_mcp.providers.errors import map_api_error, network_error

BASE_URL = "https://www.googleapis.com/youtube/v3"
MAX_RETRIES = 3
RETRY_REASONS = {"backendError", "rateLimitExceeded", "userRateLimitExceeded"}
HTTP_LOGGERS = ("httpx", "httpcore", "urllib3")  # urllib3: google-auth's token refresh uses requests


def redact_http_logs() -> None:
    """Mask API keys and tokens in log records of the HTTP libraries, whichever handler later prints them."""
    for name in HTTP_LOGGERS:
        logger = logging.getLogger(name)
        if not any(isinstance(f, RedactFilter) for f in logger.filters):
            logger.addFilter(RedactFilter())


redact_http_logs()


class Credentials(Protocol):
    def access_token(self, level: str = "read") -> str: ...


def backoff_seconds(attempt: int, rng: Callable[[], float] = random.random) -> float:
    """Wait before retry number ``attempt`` (0-based): 0.5 s x 2^n plus up to 0.25 s jitter."""
    return 0.5 * (2**attempt) + 0.25 * rng()


def _is_retryable(err: YviError) -> bool:
    status = err.details.get("http_status", 0)
    if err.api_reason == "quotaExceeded" or err.code is ErrorCode.QUOTA_EXCEEDED:
        return False
    return err.api_reason in RETRY_REASONS or status == 429 or status >= 500


class LiveTransport:
    def __init__(
        self,
        settings: Settings,
        credentials: Credentials | None = None,
        *,
        client: httpx.Client | None = None,
        sleep: Callable[[float], None] = time.sleep,
        rng: Callable[[], float] = random.random,
    ) -> None:
        self.settings = settings
        self.credentials = credentials
        self.client = client or httpx.Client(base_url=BASE_URL, timeout=httpx.Timeout(30, connect=10))
        self.sleep = sleep
        self.rng = rng

    def _auth(self, call: ApiCall) -> tuple[dict[str, str], dict[str, str]]:
        """Return (extra query params, headers) for this call."""
        if call.user_scoped:
            if self.credentials is None:
                raise YviError(
                    ErrorCode.AUTH_REQUIRED,
                    "This needs you to sign in with Google.",
                    hint="Run: uv run yvi-mcp auth login",
                )
            level = "write" if call.http_method == "POST" else "read"
            return {}, {"Authorization": f"Bearer {self.credentials.access_token(level)}"}
        if self.settings.api_key is None:
            raise YviError(
                ErrorCode.AUTH_REQUIRED,
                "No YouTube API key is configured.",
                hint="Set YVI_API_KEY in your .env file (see README), or use YVI_MODE=fixture.",
            )
        return {"key": self.settings.api_key.get_secret_value()}, {}

    def _once(self, call: ApiCall) -> dict:
        extra, headers = self._auth(call)
        try:
            response = self.client.request(
                call.http_method,
                call.path,
                params={**call.params, **extra},
                json=call.body if call.http_method == "POST" else None,
                headers=headers,
            )
        except httpx.TimeoutException:
            raise network_error("timeout") from None
        except httpx.TransportError:
            raise network_error("connection error") from None
        if response.is_success:
            return response.json() if response.content else {}
        try:
            body = response.json()
        except ValueError:
            body = None
        raise map_api_error(response.status_code, body)

    def send(self, call: ApiCall) -> dict:
        for attempt in range(MAX_RETRIES + 1):
            try:
                return self._once(call)
            except YviError as err:
                retryable = _is_retryable(err) or err.api_reason in {"timeout", "connection error"}
                if not retryable or attempt == MAX_RETRIES:
                    raise
                self.sleep(backoff_seconds(attempt, self.rng))
        raise AssertionError("unreachable")  # pragma: no cover

    def close(self) -> None:
        self.client.close()
