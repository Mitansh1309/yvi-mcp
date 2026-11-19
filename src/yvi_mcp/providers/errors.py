"""Map YouTube API error responses to ``YviError`` (docs/contracts.md B6, IR-12).

The original YouTube ``reason`` is kept in ``YviError.api_reason`` for logs. Messages never include the
request URL, so API keys and tokens cannot leak through an error.
"""

# Owner: PK, Day 2

from yvi_mcp.errors import ErrorCode, YviError

QUOTA_HINT = (
    "The daily YouTube quota is used up; it resets at midnight Pacific Time (13:30 IST). "
    "Check `uv run yvi-mcp quota status`, or work in fixture mode (YVI_MODE=fixture) until then."
)

_BY_REASON: dict[str, tuple[ErrorCode, str, str]] = {
    "quotaExceeded": (ErrorCode.QUOTA_EXCEEDED, "YouTube reports the daily quota is exhausted.", QUOTA_HINT),
    "dailyLimitExceeded": (
        ErrorCode.QUOTA_EXCEEDED,
        "YouTube reports the daily limit is reached.",
        QUOTA_HINT,
    ),
    "rateLimitExceeded": (
        ErrorCode.RATE_LIMITED,
        "YouTube is rate-limiting requests.",
        "Wait a minute and try again.",
    ),
    "userRateLimitExceeded": (
        ErrorCode.RATE_LIMITED,
        "YouTube is rate-limiting this user.",
        "Wait a minute and try again.",
    ),
    "youtubeSignupRequired": (
        ErrorCode.CHANNEL_REQUIRED,
        "This Google account has no YouTube channel, so it cannot create playlists.",
        "Create a channel at https://www.youtube.com/create_channel, then try again.",
    ),
    "insufficientPermissions": (
        ErrorCode.INSUFFICIENT_SCOPE,
        "The sign-in does not include the permission this action needs.",
        "Run: uv run yvi-mcp auth login --write",
    ),
    "forbidden": (
        ErrorCode.INSUFFICIENT_SCOPE,
        "YouTube refused this request for the current sign-in.",
        "Run: uv run yvi-mcp auth login --write",
    ),
    "authError": (
        ErrorCode.AUTH_REQUIRED,
        "YouTube did not accept the sign-in.",
        "Run: uv run yvi-mcp auth login",
    ),
    "invalid_grant": (
        ErrorCode.AUTH_REQUIRED,
        "The sign-in has expired or was revoked (Testing-mode tokens last 7 days).",
        "Run: uv run yvi-mcp auth login",
    ),
    "videoNotFound": (
        ErrorCode.NOT_FOUND,
        "Video not found, private or deleted.",
        "Check the video URL or ID.",
    ),
    "playlistNotFound": (
        ErrorCode.NOT_FOUND,
        "Playlist not found or not accessible.",
        "Check the playlist URL or ID.",
    ),
    "channelNotFound": (
        ErrorCode.NOT_FOUND,
        "Channel not found.",
        "Check the handle or paste the channel URL.",
    ),
    "subscriptionNotFound": (
        ErrorCode.NOT_FOUND,
        "Subscription not found.",
        "Refresh your subscriptions and try again.",
    ),
    "invalidParameter": (
        ErrorCode.INVALID_INPUT,
        "YouTube rejected a request parameter.",
        "Check the inputs and try again.",
    ),
    "badRequest": (
        ErrorCode.INVALID_INPUT,
        "YouTube rejected the request.",
        "Check the inputs and try again.",
    ),
    "backendError": (
        ErrorCode.UPSTREAM_ERROR,
        "YouTube had an internal error.",
        "Try again in a minute.",
    ),
}

_UPSTREAM = (ErrorCode.UPSTREAM_ERROR, "Unexpected response from YouTube.", "Try again in a minute.")


def _reason(body: dict | None) -> str | None:
    """Pull the YouTube/OAuth reason out of an error body."""
    if not isinstance(body, dict):
        return None
    error = body.get("error")
    if isinstance(error, str):  # OAuth token endpoint: {"error": "invalid_grant", ...}
        return error
    if isinstance(error, dict):
        errors = error.get("errors")
        if isinstance(errors, list) and errors and isinstance(errors[0], dict):
            reason = errors[0].get("reason")
            if reason:
                return str(reason)
        status = error.get("status")
        if status == "UNAUTHENTICATED":
            return "authError"
    return None


def map_api_error(status: int, body: dict | None) -> YviError:
    """Turn an HTTP status and parsed error body into a ``YviError`` (table in contracts B6)."""
    reason = _reason(body)
    if reason in _BY_REASON:
        code, message, hint = _BY_REASON[reason]
    elif status == 401:
        code, message, hint = _BY_REASON["authError"]
    elif status == 429:
        code, message, hint = _BY_REASON["rateLimitExceeded"]
    elif status == 404:
        code, message, hint = ErrorCode.NOT_FOUND, "Not found on YouTube.", "Check the URL or ID."
    elif status == 400:
        code, message, hint = _BY_REASON["badRequest"]
    elif status >= 500:
        code, message, hint = _BY_REASON["backendError"]
    else:
        code, message, hint = _UPSTREAM
    return YviError(code, message, hint=hint, details={"http_status": status}, api_reason=reason)


def network_error(kind: str) -> YviError:
    """A timeout or connection failure, after retries (IR-18). ``kind`` is e.g. "timeout"."""
    return YviError(
        ErrorCode.UPSTREAM_ERROR,
        f"Could not reach YouTube ({kind}).",
        hint="Check your internet connection and try again.",
        api_reason=kind,
    )
