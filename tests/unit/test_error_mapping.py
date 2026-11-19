import pytest

from yvi_mcp.errors import ErrorCode
from yvi_mcp.providers.errors import map_api_error, network_error


def body(reason: str, code: int = 403, message: str = "msg") -> dict:
    return {"error": {"code": code, "message": message, "errors": [{"reason": reason, "domain": "youtube"}]}}


@pytest.mark.req("IR-12")
@pytest.mark.parametrize(
    ("status", "reason", "expected"),
    [
        (403, "quotaExceeded", ErrorCode.QUOTA_EXCEEDED),
        (403, "dailyLimitExceeded", ErrorCode.QUOTA_EXCEEDED),
        (403, "rateLimitExceeded", ErrorCode.RATE_LIMITED),
        (403, "userRateLimitExceeded", ErrorCode.RATE_LIMITED),
        (403, "youtubeSignupRequired", ErrorCode.CHANNEL_REQUIRED),
        (403, "insufficientPermissions", ErrorCode.INSUFFICIENT_SCOPE),
        (403, "forbidden", ErrorCode.INSUFFICIENT_SCOPE),
        (401, "authError", ErrorCode.AUTH_REQUIRED),
        (404, "videoNotFound", ErrorCode.NOT_FOUND),
        (404, "playlistNotFound", ErrorCode.NOT_FOUND),
        (404, "channelNotFound", ErrorCode.NOT_FOUND),
        (404, "subscriptionNotFound", ErrorCode.NOT_FOUND),
        (400, "invalidParameter", ErrorCode.INVALID_INPUT),
        (400, "badRequest", ErrorCode.INVALID_INPUT),
        (500, "backendError", ErrorCode.UPSTREAM_ERROR),
    ],
)
def test_reason_table(status, reason, expected):
    err = map_api_error(status, body(reason, status))
    assert err.code is expected
    assert err.api_reason == reason
    assert err.hint, "every error needs a next-step hint (IR-4)"
    assert err.details["http_status"] == status


@pytest.mark.req("IR-12")
@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (401, ErrorCode.AUTH_REQUIRED),
        (429, ErrorCode.RATE_LIMITED),
        (404, ErrorCode.NOT_FOUND),
        (400, ErrorCode.INVALID_INPUT),
        (500, ErrorCode.UPSTREAM_ERROR),
        (503, ErrorCode.UPSTREAM_ERROR),
        (418, ErrorCode.UPSTREAM_ERROR),
    ],
)
def test_status_only_fallbacks(status, expected):
    err = map_api_error(status, None)
    assert err.code is expected
    assert err.api_reason is None


@pytest.mark.req("IR-12")
def test_unknown_reason_is_upstream_error():
    err = map_api_error(403, body("somethingNew"))
    assert err.code is ErrorCode.UPSTREAM_ERROR
    assert err.api_reason == "somethingNew"


@pytest.mark.req("IR-12", "FR-6.3")
def test_oauth_invalid_grant_body():
    err = map_api_error(
        400, {"error": "invalid_grant", "error_description": "Token has been expired or revoked."}
    )
    assert err.code is ErrorCode.AUTH_REQUIRED
    assert "7 days" in err.message
    assert "auth login" in err.hint


@pytest.mark.req("IR-12")
def test_unauthenticated_status_without_errors_list():
    err = map_api_error(401, {"error": {"code": 401, "status": "UNAUTHENTICATED"}})
    assert err.code is ErrorCode.AUTH_REQUIRED
    assert err.api_reason == "authError"


@pytest.mark.req("IR-12")
@pytest.mark.parametrize(
    "weird", [{}, {"error": {}}, {"error": {"errors": []}}, {"error": {"errors": ["x"]}}, []]
)
def test_malformed_bodies_do_not_crash(weird):
    assert map_api_error(500, weird).code is ErrorCode.UPSTREAM_ERROR


@pytest.mark.req("IR-4")
def test_quota_hint_mentions_reset_time():
    err = map_api_error(403, body("quotaExceeded"))
    assert "13:30 IST" in err.hint
    assert str(err).startswith("QUOTA_EXCEEDED: ")


@pytest.mark.req("IR-18")
def test_network_error():
    err = network_error("timeout")
    assert err.code is ErrorCode.UPSTREAM_ERROR
    assert "timeout" in err.message and err.hint
