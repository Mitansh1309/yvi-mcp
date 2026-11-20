import httpx
import pytest
import respx

from yvi_mcp.config import Settings
from yvi_mcp.errors import ErrorCode, YviError
from yvi_mcp.providers.base import ApiCall
from yvi_mcp.transports.live import BASE_URL, MAX_RETRIES, LiveTransport, backoff_seconds

KEY = "TEST-AIzaFakeKeyForUnitTests000000000000"
VIDEOS = f"{BASE_URL}/videos"


def err_body(reason: str, code: int) -> dict:
    return {"error": {"code": code, "message": "x", "errors": [{"reason": reason}]}}


class Token:
    def __init__(self):
        self.levels = []

    def access_token(self, level: str = "read") -> str:
        self.levels.append(level)
        return "TEST-ya29-access-token"


def transport(credentials=None, **kw):
    sleeps = []
    settings = Settings(_env_file=None, mode="live", api_key=KEY, **kw)
    t = LiveTransport(settings, credentials, sleep=sleeps.append, rng=lambda: 0.0)
    return t, sleeps


GET = ApiCall("videos.list", "GET", "/videos", {"part": "snippet", "id": "LA000000001"})
MINE = ApiCall("playlists.list", "GET", "/playlists", {"part": "snippet", "mine": "true"}, user_scoped=True)
INSERT = ApiCall(
    "playlists.insert",
    "POST",
    "/playlists",
    {"part": "snippet,status"},
    body={"snippet": {"title": "t"}},
    user_scoped=True,
)


@respx.mock
@pytest.mark.req("IR-17", "IR-18")
def test_ok_adds_key_only_for_public_calls():
    route = respx.get(VIDEOS).mock(return_value=httpx.Response(200, json={"items": [1]}))
    t, _ = transport()
    assert t.send(GET) == {"items": [1]}
    request = route.calls.last.request
    assert request.url.scheme == "https" and request.url.host == "www.googleapis.com"
    assert request.url.params["key"] == KEY and request.url.params["id"] == "LA000000001"
    assert "authorization" not in request.headers


@respx.mock
@pytest.mark.req("IR-13", "NFR-SEC-1")
def test_user_scoped_uses_bearer_and_no_key():
    route = respx.get(f"{BASE_URL}/playlists").mock(return_value=httpx.Response(200, json={"items": []}))
    token = Token()
    t, _ = transport(token)
    t.send(MINE)
    request = route.calls.last.request
    assert request.headers["authorization"] == "Bearer TEST-ya29-access-token"
    assert "key" not in request.url.params
    assert token.levels == ["read"]


@respx.mock
@pytest.mark.req("FR-6.2")
def test_post_sends_json_body_with_write_token():
    route = respx.post(f"{BASE_URL}/playlists").mock(return_value=httpx.Response(200, json={"id": "PL1"}))
    token = Token()
    t, _ = transport(token)
    assert t.send(INSERT) == {"id": "PL1"}
    assert route.calls.last.request.content == b'{"snippet":{"title":"t"}}'
    assert token.levels == ["write"]


@pytest.mark.req("FR-6.1")
def test_user_scoped_without_credentials_needs_login():
    t, _ = transport()
    with pytest.raises(YviError) as info:
        t.send(MINE)
    assert info.value.code is ErrorCode.AUTH_REQUIRED and "auth login" in info.value.hint


@pytest.mark.req("IR-4")
def test_public_call_without_key():
    t = LiveTransport(Settings(_env_file=None, mode="live"), sleep=lambda s: None)
    with pytest.raises(YviError) as info:
        t.send(GET)
    assert info.value.code is ErrorCode.AUTH_REQUIRED and "YVI_API_KEY" in info.value.hint


@respx.mock
@pytest.mark.req("IR-18")
def test_500_500_200_retries_then_succeeds():
    route = respx.get(VIDEOS).mock(
        side_effect=[httpx.Response(500), httpx.Response(500), httpx.Response(200, json={"items": []})]
    )
    t, sleeps = transport()
    assert t.send(GET) == {"items": []}
    assert route.call_count == 3
    assert sleeps == [0.5, 1.0]


@respx.mock
@pytest.mark.req("IR-18")
def test_four_500s_give_upstream_error():
    route = respx.get(VIDEOS).mock(return_value=httpx.Response(500, json=err_body("backendError", 500)))
    t, sleeps = transport()
    with pytest.raises(YviError) as info:
        t.send(GET)
    assert info.value.code is ErrorCode.UPSTREAM_ERROR
    assert route.call_count == MAX_RETRIES + 1 == 4
    assert sleeps == [0.5, 1.0, 2.0]


@respx.mock
@pytest.mark.req("IR-18")
def test_rate_limit_four_times_gives_rate_limited():
    route = respx.get(VIDEOS).mock(return_value=httpx.Response(403, json=err_body("rateLimitExceeded", 403)))
    t, _ = transport()
    with pytest.raises(YviError) as info:
        t.send(GET)
    assert info.value.code is ErrorCode.RATE_LIMITED
    assert route.call_count == 4


@respx.mock
@pytest.mark.req("IR-18", "FR-7.5")
def test_quota_exceeded_is_not_retried():
    route = respx.get(VIDEOS).mock(return_value=httpx.Response(403, json=err_body("quotaExceeded", 403)))
    t, sleeps = transport()
    with pytest.raises(YviError) as info:
        t.send(GET)
    assert info.value.code is ErrorCode.QUOTA_EXCEEDED
    assert route.call_count == 1 and sleeps == []


@respx.mock
@pytest.mark.req("IR-12")
def test_not_found_is_not_retried():
    route = respx.get(VIDEOS).mock(return_value=httpx.Response(404, json=err_body("videoNotFound", 404)))
    t, _ = transport()
    with pytest.raises(YviError) as info:
        t.send(GET)
    assert info.value.code is ErrorCode.NOT_FOUND and route.call_count == 1


@respx.mock
@pytest.mark.req("IR-18")
def test_timeout_gives_upstream_error_after_retries():
    route = respx.get(VIDEOS).mock(side_effect=httpx.ConnectTimeout("slow"))
    t, sleeps = transport()
    with pytest.raises(YviError) as info:
        t.send(GET)
    assert info.value.code is ErrorCode.UPSTREAM_ERROR and "timeout" in info.value.message
    assert route.call_count == 4 and len(sleeps) == 3


@respx.mock
@pytest.mark.req("IR-18")
def test_connection_error_then_success():
    route = respx.get(VIDEOS).mock(
        side_effect=[httpx.ConnectError("refused"), httpx.Response(200, json={"items": []})]
    )
    t, _ = transport()
    assert t.send(GET) == {"items": []}
    assert route.call_count == 2


@respx.mock
@pytest.mark.req("IR-12")
def test_non_json_error_body():
    respx.get(VIDEOS).mock(return_value=httpx.Response(400, text="<html>bad</html>"))
    t, _ = transport()
    with pytest.raises(YviError) as info:
        t.send(GET)
    assert info.value.code is ErrorCode.INVALID_INPUT


@respx.mock
@pytest.mark.req("IR-18")
def test_empty_success_body():
    respx.get(VIDEOS).mock(return_value=httpx.Response(204))
    t, _ = transport()
    assert t.send(GET) == {}


@respx.mock
@pytest.mark.req("NFR-SEC-1", "NFR-SEC-2")
@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(500),
        httpx.Response(403, json=err_body("quotaExceeded", 403)),
        httpx.ConnectTimeout("t"),
    ],
)
def test_key_and_token_never_in_error_text(response):
    respx.get(VIDEOS).mock(side_effect=lambda request: _raise_or_return(response))
    t, _ = transport(Token())
    with pytest.raises(YviError) as info:
        t.send(GET)
    text = f"{info.value} {info.value!r} {info.value.details} {info.value.hint}"
    assert KEY not in text and "TEST-ya29" not in text


def _raise_or_return(response):
    if isinstance(response, Exception):
        raise response
    return response


@pytest.mark.req("IR-18")
def test_backoff_formula():
    assert backoff_seconds(0, lambda: 0.0) == 0.5
    assert backoff_seconds(2, lambda: 1.0) == 2.25
