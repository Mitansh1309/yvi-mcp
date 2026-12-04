import time
from datetime import UTC, datetime

import httpx
import pytest
import respx

from yvi_mcp.auth.manager import EXPIRED_MESSAGE, LOGIN_HINT
from yvi_mcp.cache.store import CacheStore
from yvi_mcp.config import Settings
from yvi_mcp.errors import ErrorCode, YviError
from yvi_mcp.providers.base import ApiCall, FixedClock
from yvi_mcp.quota.ledger import Ledger
from yvi_mcp.runtime import CallInfo, current_call
from yvi_mcp.server.schemas import VideoDetailsResult
from yvi_mcp.transports.caching import CachingTransport
from yvi_mcp.transports.live import BASE_URL, LiveTransport
from yvi_mcp.transports.quota import QuotaTrackingTransport

pytestmark = pytest.mark.anyio

VIDEO = {"refs": ["LA000000001"]}


def _quota(result):
    return VideoDetailsResult.model_validate(result.structuredContent).quota


@pytest.mark.req("FR-7.8", "FR-7.1")
async def test_second_identical_call_costs_nothing(mcp_client, mcp_app):
    first = await mcp_client.call_tool("get_video_details", VIDEO)
    second = await mcp_client.call_tool("get_video_details", VIDEO)
    assert first.isError is False and second.isError is False
    assert _quota(first).units >= 1 and _quota(first).cache_hits == 0
    assert _quota(second).units == 0 and _quota(second).cache_hits == 1
    assert first.structuredContent["videos"] == second.structuredContent["videos"]
    ledger = mcp_app.yvi_context.ledger
    rows = ledger.conn.execute("SELECT api_method, cost, outcome FROM ledger WHERE cache_hit = 1").fetchall()
    assert rows == [("videos.list", 0, "cache_hit")]


@pytest.mark.req("FR-7.8")
async def test_fresh_true_refetches_and_refreshes_the_cache(mcp_client):
    await mcp_client.call_tool("get_video_details", VIDEO)
    fresh = await mcp_client.call_tool("get_video_details", {**VIDEO, "fresh": True})
    assert _quota(fresh).units >= 1 and _quota(fresh).cache_hits == 0
    again = await mcp_client.call_tool("get_video_details", VIDEO)
    assert _quota(again).units == 0 and _quota(again).cache_hits == 1


@pytest.mark.req("NFR-PERF-1")
async def test_cached_reads_answer_within_one_second(mcp_client):
    await mcp_client.call_tool("get_video_details", VIDEO)
    timings = []
    for _ in range(20):
        start = time.perf_counter()
        result = await mcp_client.call_tool("get_video_details", VIDEO)
        timings.append(time.perf_counter() - start)
        assert _quota(result).cache_hits == 1
    timings.sort()
    assert timings[int(0.95 * len(timings)) - 1] < 1.0  # p95


class Recorder:
    """Inner transport that counts requests."""

    def __init__(self, fail: YviError | None = None):
        self.calls: list[ApiCall] = []
        self.fail = fail

    def send(self, call: ApiCall) -> dict:
        self.calls.append(call)
        if self.fail:
            raise self.fail
        return {"items": [{"id": f"PL{len(self.calls)}"}]}


@pytest.fixture
def chain(tmp_path):
    settings = Settings(_env_file=None, mode="fixture", data_dir=tmp_path)
    clock = FixedClock(datetime(2026, 11, 23, 10, tzinfo=UTC))
    ledger = Ledger(settings, clock=clock)
    store = CacheStore(settings, clock, conn=ledger.conn)
    recorder = Recorder()
    transport = CachingTransport(QuotaTrackingTransport(recorder, ledger), store, ledger)
    yield transport, recorder, store, ledger
    ledger.close()


@pytest.mark.req("FR-7.8")
def test_post_is_never_cached(chain):
    transport, recorder, store, ledger = chain
    call = ApiCall("playlists.insert", "POST", "/playlists", {"part": "snippet"}, {"snippet": {}}, True)
    assert transport.send(call) == {"items": [{"id": "PL1"}]}
    assert transport.send(call) == {"items": [{"id": "PL2"}]}
    assert len(recorder.calls) == 2 and store.count() == 0
    assert ledger.conn.execute("SELECT SUM(cache_hit) FROM ledger").fetchone() == (0,)


@pytest.mark.req("FR-7.8")
def test_errors_are_not_cached(chain):
    transport, recorder, store, _ = chain
    recorder.fail = YviError(ErrorCode.UPSTREAM_ERROR, "boom", details={"http_status": 500})
    call = ApiCall("videos.list", "GET", "/videos", {"id": "LA000000001"})
    for _ in range(2):
        with pytest.raises(YviError):
            transport.send(call)
    assert len(recorder.calls) == 2 and store.count() == 0


@pytest.mark.req("FR-7.8", "FR-7.5")
def test_cache_hits_are_served_even_when_quota_is_exhausted(chain):
    transport, recorder, _, ledger = chain
    call = ApiCall("videos.list", "GET", "/videos", {"id": "LA000000001"})
    first = transport.send(call)
    ledger.mark_exhausted("units")
    assert transport.send(call) == first
    assert len(recorder.calls) == 1


@pytest.mark.req("FR-7.8")
def test_hits_are_attributed_to_the_current_tool_call(chain):
    transport, _, _, ledger = chain
    call = ApiCall("search.list", "GET", "/search", {"q": "pasta"})
    transport.send(call)
    token = current_call.set(CallInfo(tool_name="search_videos", call_id="c1"))
    try:
        transport.send(call)
    finally:
        current_call.reset(token)
    assert ledger.usage_for_call("c1") == {"units": 0, "search_calls": 0, "cache_hits": 1}
    assert ledger.usage() == {"units": 0, "search": 1}  # only the first request was charged


@pytest.mark.req("FR-7.8", "NFR-SEC-6")
def test_a_successful_write_clears_cached_personal_data(chain):
    transport, recorder, store, _ = chain
    mine = ApiCall("playlists.list", "GET", "/playlists", {"mine": "true"}, user_scoped=True)
    public = ApiCall("videos.list", "GET", "/videos", {"id": "LA000000001"})
    transport.send(mine)
    transport.send(public)
    assert store.count() == 2
    insert = ApiCall("playlists.insert", "POST", "/playlists", {"part": "snippet"}, {"snippet": {}}, True)
    transport.send(insert)
    assert store.count() == 1  # only the public video is still cached
    transport.send(mine)
    assert [c.api_method for c in recorder.calls].count("playlists.list") == 2  # re-read after the write


@pytest.mark.req("FR-7.8")
def test_a_failed_write_keeps_the_cache(chain):
    transport, recorder, store, _ = chain
    transport.send(ApiCall("playlists.list", "GET", "/playlists", {"mine": "true"}, user_scoped=True))
    recorder.fail = YviError(ErrorCode.CHANNEL_REQUIRED, "no channel", details={"http_status": 403})
    with pytest.raises(YviError):
        transport.send(ApiCall("playlists.insert", "POST", "/playlists", {}, {"snippet": {}}, True))
    assert store.count() == 1


MINE = ApiCall("playlists.list", "GET", "/playlists", {"mine": "true"}, user_scoped=True)
LIKED = ApiCall("videos.list", "GET", "/videos", {"myRating": "like"}, user_scoped=True)
PUBLIC = ApiCall("videos.list", "GET", "/videos", {"id": "LA000000001"})


def _user_rows(store) -> int:
    return store.conn.execute("SELECT COUNT(*) FROM cache WHERE user_scoped = 1").fetchone()[0]


@pytest.mark.req("NFR-SEC-6")
def test_a_refused_sign_in_purges_cached_personal_data(chain):
    """A revoked sign-in shows up on the next user-scoped call; its personal rows go then, not at logout."""
    transport, recorder, store, _ = chain
    transport.send(MINE)
    transport.send(PUBLIC)
    assert store.count() == 2 and _user_rows(store) == 1
    recorder.fail = YviError(ErrorCode.AUTH_REQUIRED, EXPIRED_MESSAGE, hint=LOGIN_HINT)
    with pytest.raises(YviError) as raised:
        transport.send(LIKED)
    assert raised.value.code is ErrorCode.AUTH_REQUIRED  # the tool still gets the same error and hint
    assert _user_rows(store) == 0 and store.count() == 1  # the public video stays cached


@pytest.mark.req("NFR-SEC-6")
def test_other_failures_keep_cached_personal_data(chain):
    transport, recorder, store, _ = chain
    transport.send(MINE)
    failures = [
        (LIKED, YviError(ErrorCode.UPSTREAM_ERROR, "boom", details={"http_status": 500})),
        (LIKED, YviError(ErrorCode.QUOTA_EXCEEDED, "quota")),
        # A missing API key fails a public call with AUTH_REQUIRED too; that is not a refused sign-in.
        (PUBLIC, YviError(ErrorCode.AUTH_REQUIRED, "No YouTube API key is configured.")),
    ]
    for call, error in failures:
        recorder.fail = error
        with pytest.raises(YviError):
            transport.send(call)
    assert _user_rows(store) == 1


class RevokedToken:
    """What ``TokenManager.access_token`` raises when Google refuses the refresh (invalid_grant)."""

    def access_token(self, level: str = "read") -> str:
        raise YviError(ErrorCode.AUTH_REQUIRED, EXPIRED_MESSAGE, hint=LOGIN_HINT)


class ValidToken:
    def access_token(self, level: str = "read") -> str:
        return "TEST-ya29-access-token"


@pytest.mark.req("NFR-SEC-6", "FR-6.3")
@pytest.mark.parametrize("detected_by", ["refresh refused", "401 from YouTube"])
@respx.mock
def test_revocation_seen_by_the_live_transport_purges_personal_data(tmp_path, detected_by):
    settings = Settings(_env_file=None, mode="live", api_key="TEST-AIzaFakeKey", data_dir=tmp_path)
    clock = FixedClock(datetime(2026, 12, 4, 18, tzinfo=UTC))
    ledger = Ledger(settings, clock=clock)
    store = CacheStore(settings, clock, conn=ledger.conn)
    store.put("mine", "playlists.list", True, {"items": [{"id": "PLmine"}]})
    credentials = RevokedToken() if detected_by == "refresh refused" else ValidToken()
    live = LiveTransport(settings, credentials, sleep=lambda s: None, rng=lambda: 0.0)
    route = respx.get(f"{BASE_URL}/videos").mock(
        return_value=httpx.Response(401, json={"error": {"code": 401, "errors": [{"reason": "authError"}]}})
    )
    transport = CachingTransport(QuotaTrackingTransport(live, ledger), store, ledger)
    try:
        with pytest.raises(YviError) as raised:
            transport.send(LIKED)
        assert raised.value.code is ErrorCode.AUTH_REQUIRED
        assert route.called is (detected_by == "401 from YouTube")
        assert _user_rows(store) == 0
    finally:
        ledger.close()
