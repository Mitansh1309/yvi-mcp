"""Platform failures through the real tools: quota, rate limits, server errors, sign-in, bad input (TQ-4).

Fixture mode, with faults injected into the simulated API (``FixtureTransport(fail=...)``). Retries live in
``LiveTransport``, so the retry cases run the real live transport over the fixture API with no waiting
(``httpx.MockTransport``, no network).
"""

# Owner: PK, Day 9

import contextlib
import json

import httpx
import pytest
from mcp.shared.memory import create_connected_server_and_client_session

from yvi_mcp.auth.manager import FixtureTokenManager
from yvi_mcp.config import Settings
from yvi_mcp.errors import YviError
from yvi_mcp.providers.base import ApiCall
from yvi_mcp.server.app import create_app
from yvi_mcp.server.context import build_context
from yvi_mcp.transports.auth import AuthCheckingTransport
from yvi_mcp.transports.fixture import FixtureTransport
from yvi_mcp.transports.live import BASE_URL, MAX_RETRIES, LiveTransport

pytestmark = pytest.mark.anyio

VIDEO = "LA000000001"
FAKE_API_KEY = "TEST-AIzaFAKEkey-0123456789abcdefghijklmnop"  # allow-listed in .gitleaks.toml (TEST-)


class SpyTransport:
    """Records the API method of every request that reaches the (simulated) API."""

    def __init__(self, inner):
        self.inner = inner
        self.sent: list[str] = []

    def send(self, call: ApiCall) -> dict:
        self.sent.append(call.api_method)
        return self.inner.send(call)


@contextlib.asynccontextmanager
async def fixture_server(tmp_path, fail: dict | None = None, **settings):
    """``async with fixture_server(tmp_path, fail) as (client, ctx, spy)``."""
    values = {"mode": "fixture", "data_dir": tmp_path, "read_only": False}
    config = Settings(_env_file=None, **(values | settings))
    tokens = FixtureTokenManager(config)
    spy = SpyTransport(FixtureTransport(fail=fail or {}, profile=config.fixture_user))
    ctx = build_context(config, base_transport=AuthCheckingTransport(spy, tokens), token_manager=tokens)
    app = create_app(config, ctx)
    try:
        async with create_connected_server_and_client_session(app._mcp_server) as client:
            yield client, ctx, spy
    finally:
        ctx.ledger.conn.close()


def _google(fixture: FixtureTransport, seen: list[httpx.Request]) -> httpx.MockTransport:
    """Answers YouTube Data API requests from the fixture corpus, as www.googleapis.com would."""

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        resource = request.url.path.rsplit("/", 1)[-1]
        call = ApiCall(
            api_method=f"{resource}.{'insert' if request.method == 'POST' else 'list'}",
            http_method=request.method,
            path=f"/{resource}",
            params={k: v for k, v in request.url.params.items() if k != "key"},
            body=json.loads(request.content) if request.content else None,
            user_scoped="authorization" in request.headers,
        )
        try:
            return httpx.Response(200, json=fixture.send(call))
        except YviError as err:
            status = int(err.details.get("http_status", 400))
            reason = err.api_reason or "badRequest"
            return httpx.Response(status, json={"error": {"code": status, "errors": [{"reason": reason}]}})

    return httpx.MockTransport(handler)


@contextlib.asynccontextmanager
async def live_server(tmp_path, fail: dict):
    """Live mode (real ``LiveTransport`` and its retries) against the simulated API; sleeps are skipped."""
    config = Settings(_env_file=None, mode="live", api_key=FAKE_API_KEY, data_dir=tmp_path, read_only=False)
    tokens = FixtureTokenManager(config)
    seen: list[httpx.Request] = []
    http = httpx.Client(base_url=BASE_URL, transport=_google(FixtureTransport(fail=fail), seen))
    waits: list[float] = []
    base = LiveTransport(config, tokens, client=http, sleep=waits.append)
    ctx = build_context(config, base_transport=base, token_manager=tokens)
    app = create_app(config, ctx)
    try:
        async with create_connected_server_and_client_session(app._mcp_server) as client:
            yield client, seen, waits
    finally:
        http.close()
        ctx.ledger.conn.close()


def _text(result) -> str:
    return result.content[0].text if result.content else ""


def _video_requests(seen: list[httpx.Request]) -> list[httpx.Request]:
    return [r for r in seen if r.url.path.endswith("/videos") and r.url.params.get("id") == VIDEO]


# ---- quota


@pytest.mark.req("TQ-4", "FR-7.5", "FR-7.1")
async def test_quota_exceeded_mid_tool_marks_the_bucket_and_later_searches_fail_fast(tmp_path):
    async with fixture_server(tmp_path, {"search.list": "quotaExceeded"}) as (client, ctx, spy):
        result = await client.call_tool("find_similar_videos", {"video_ref": VIDEO, "max_results": 3})
        assert result.isError
        assert _text(result).startswith("QUOTA_EXCEEDED: ")
        assert "Next step: " in _text(result)
        assert spy.sent == ["videos.list", "search.list"]  # the second API call failed
        assert ctx.ledger.is_exhausted("search")
        assert not ctx.ledger.is_exhausted("units")

        spy.sent.clear()
        search = await client.call_tool("search_videos", {"query": "linear algebra"})
        assert search.isError
        assert _text(search).startswith("QUOTA_EXCEEDED: ")
        assert "YVI_BUDGET" not in _text(search)  # raising the local budget cannot help (defect #16)
        assert spy.sent == []  # failed fast: nothing was sent

        details = await client.call_tool("get_video_details", {"refs": [VIDEO]})
        assert not details.isError  # tools that need no search still work
        assert "search.list" not in spy.sent


# ---- rate limits and server errors (retries happen in the live transport)


@pytest.mark.req("TQ-4", "IR-18")
async def test_rate_limited_four_times_gives_rate_limited(tmp_path):
    async with live_server(tmp_path, {"videos.list": "rateLimitExceeded:4"}) as (client, seen, waits):
        result = await client.call_tool("get_video_details", {"refs": [VIDEO]})
    assert result.isError
    assert _text(result).startswith("RATE_LIMITED: ")
    assert "Next step: " in _text(result)
    assert len(_video_requests(seen)) == MAX_RETRIES + 1  # the first try and three retries
    assert len(waits) == MAX_RETRIES


@pytest.mark.req("TQ-4", "IR-18")
async def test_rate_limited_twice_then_succeeds(tmp_path):
    async with live_server(tmp_path, {"videos.list": "rateLimitExceeded:2"}) as (client, seen, waits):
        result = await client.call_tool("get_video_details", {"refs": [VIDEO]})
    assert not result.isError, _text(result)
    assert [v["id"] for v in result.structuredContent["videos"]] == [VIDEO]
    assert len(_video_requests(seen)) == 3
    assert len(waits) == 2


@pytest.mark.req("TQ-4", "IR-18", "IR-12")
async def test_backend_error_four_times_gives_upstream_error(tmp_path):
    async with live_server(tmp_path, {"videos.list": "backendError:4"}) as (client, seen, _waits):
        result = await client.call_tool("get_video_details", {"refs": [VIDEO]})
    assert result.isError
    assert _text(result).startswith("UPSTREAM_ERROR: ")
    assert "Next step: " in _text(result)
    assert len(_video_requests(seen)) == MAX_RETRIES + 1


@pytest.mark.req("TQ-4", "FR-7.5")
async def test_quota_exceeded_is_never_retried(tmp_path):
    async with live_server(tmp_path, {"videos.list": "quotaExceeded"}) as (client, seen, waits):
        result = await client.call_tool("get_video_details", {"refs": [VIDEO]})
    assert _text(result).startswith("QUOTA_EXCEEDED: ")
    assert len(_video_requests(seen)) == 1
    assert waits == []


# ---- sign-in and channel


@pytest.mark.req("TQ-4", "FR-6.3")
async def test_expired_sign_in_blocks_personal_tools_only(tmp_path):
    async with fixture_server(tmp_path, fixture_auth="expired") as (client, _ctx, spy):
        result = await client.call_tool("recommend_videos", {"max_results": 3})
        assert result.isError
        assert _text(result).startswith("AUTH_REQUIRED: ")
        assert "auth login" in _text(result)
        assert spy.sent == []  # refused before any request

        details = await client.call_tool("get_video_details", {"refs": [VIDEO]})
        assert not details.isError  # public data still works (FR-6.3)
        assert [v["id"] for v in details.structuredContent["videos"]] == [VIDEO]


@pytest.mark.req("TQ-4", "FR-5.13")
async def test_create_without_a_youtube_channel_is_channel_required(tmp_path):
    fail = {"playlists.insert": "youtubeSignupRequired"}
    async with fixture_server(tmp_path, fail) as (client, _ctx, spy):
        plan = (
            await client.call_tool("plan_playlist", {"request": "1 hour of linear algebra"})
        ).structuredContent
        spy.sent.clear()
        args = {"plan_id": plan["plan_id"], "confirmation_token": plan["confirmation_token"]}
        result = await client.call_tool("create_playlist", args)
        assert result.isError
        assert _text(result).startswith("CHANNEL_REQUIRED: ")
        assert "youtube.com/create_channel" in _text(result)
        assert spy.sent == ["playlists.insert"]  # no item was inserted

        still_valid = await client.call_tool("analyse_playlist", {"plan_id": plan["plan_id"]})
        assert not still_valid.isError, _text(still_valid)  # the plan stays valid until it expires


# ---- invalid input


@pytest.mark.req("TQ-4", "IR-4")
@pytest.mark.parametrize(
    ("tool", "args", "field"),
    [
        ("find_similar_videos", {"video_ref": "!!not-an-id"}, "ref"),
        ("get_channel_details", {"ref": "!!not-an-id"}, "ref"),
        ("resolve_input", {"ref": "not a youtube link"}, "ref"),
    ],
)
async def test_invalid_id_is_invalid_input_with_no_request(tmp_path, tool, args, field):
    async with fixture_server(tmp_path) as (client, _ctx, spy):
        result = await client.call_tool(tool, args)
    assert result.isError
    assert _text(result).startswith("INVALID_INPUT: ")
    assert field in _text(result)
    assert "Next step: " in _text(result)
    assert spy.sent == []


@pytest.mark.req("TQ-4", "FR-8.1")
async def test_invalid_id_among_valid_ones_is_reported_per_item(tmp_path):
    async with fixture_server(tmp_path) as (client, _ctx, _spy):
        result = await client.call_tool("get_video_details", {"refs": ["!!not-an-id", VIDEO]})
    assert not result.isError
    content = result.structuredContent
    assert [v["id"] for v in content["videos"]] == [VIDEO]
    assert [(e["ref"], e["code"]) for e in content["errors"]] == [("!!not-an-id", "INVALID_INPUT")]
