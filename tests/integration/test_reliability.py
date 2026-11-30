"""One failing source degrades FR-3 and FR-4 results with a warning, never the whole call (NFR-QUAL-3).

Each personal-data source is made to fail in turn in the simulated API, and recommend_videos and
analyse_engagement are called through MCP. A partial result plus a warning is expected. Quota exhaustion
is not a partial failure, so it still fails the call.
"""

# Owner: PK, Day 9

import contextlib

import pytest
from mcp.shared.memory import create_connected_server_and_client_session

from yvi_mcp.auth.manager import FixtureTokenManager
from yvi_mcp.config import Settings
from yvi_mcp.server.app import create_app
from yvi_mcp.server.context import build_context
from yvi_mcp.transports.auth import AuthCheckingTransport
from yvi_mcp.transports.fixture import FixtureTransport

pytestmark = pytest.mark.anyio

# source -> (fault rule in the simulated API, warning the user sees)
SOURCES = {
    "likes": ({"videos.list": "backendError@myRating=like"}, "Liked videos could not be loaded."),
    "subscriptions": ({"subscriptions.list": "backendError"}, "Subscriptions could not be loaded."),
    "playlists": ({"playlists.list": "backendError"}, "Your playlists could not be loaded."),
    "playlist_items": (
        {"playlistItems.list": "backendError"},
        "Some saved playlist items could not be loaded.",
    ),
}
# Errors YouTube gives for a source that is down or unreadable for a while.
REASONS = ["backendError", "rateLimitExceeded", "videoNotFound"]


@contextlib.asynccontextmanager
async def server(tmp_path, fail: dict):
    config = Settings(_env_file=None, mode="fixture", data_dir=tmp_path, read_only=False)
    tokens = FixtureTokenManager(config)
    base = AuthCheckingTransport(FixtureTransport(fail=fail), tokens)
    ctx = build_context(config, base_transport=base, token_manager=tokens)
    app = create_app(config, ctx)
    try:
        async with create_connected_server_and_client_session(app._mcp_server) as client:
            yield client
    finally:
        ctx.ledger.conn.close()


def _text(result) -> str:
    return result.content[0].text if result.content else ""


@pytest.mark.req("NFR-QUAL-3", "FR-3.1", "TQ-4")
@pytest.mark.parametrize("source", list(SOURCES))
async def test_recommendations_survive_each_failing_source(tmp_path, source):
    fail, warning = SOURCES[source]
    async with server(tmp_path, fail) as client:
        result = await client.call_tool("recommend_videos", {"max_results": 3})
    assert not result.isError, _text(result)
    content = result.structuredContent
    assert warning in content["warnings"]
    assert content["items"], "the other sources still produce recommendations"
    assert all(item["reasons"] for item in content["items"])
    if source in ("likes", "subscriptions", "playlists"):
        assert content["profile_counts"][source] == 0


# source -> (sample sizes that drop to 0, sample sizes that must stay as in a healthy run)
ENGAGEMENT_SAMPLES = {
    "likes": (["likes"], ["subscriptions", "playlists", "playlist_items"]),
    "subscriptions": (["subscriptions"], ["likes", "playlists", "playlist_items"]),
    "playlists": (["playlists", "playlist_items"], ["likes", "subscriptions"]),
    "playlist_items": (["playlist_items"], ["likes", "subscriptions", "playlists"]),
}


@pytest.mark.req("NFR-QUAL-3", "FR-4.1", "TQ-4")
@pytest.mark.parametrize("source", list(SOURCES))
async def test_engagement_survives_each_failing_source(tmp_path, source):
    fail, warning = SOURCES[source]
    async with server(tmp_path, {}) as client:
        healthy = (await client.call_tool("analyse_engagement", {"top_k": 3})).structuredContent
    async with server(tmp_path / "failing", fail) as client:
        result = await client.call_tool("analyse_engagement", {"top_k": 3})
    assert not result.isError, _text(result)
    content = result.structuredContent
    assert healthy["warnings"] == []
    assert warning in content["warnings"]
    dropped, kept = ENGAGEMENT_SAMPLES[source]
    assert all(content["sample_sizes"][name] == 0 for name in dropped)
    assert all(content["sample_sizes"][name] == healthy["sample_sizes"][name] > 0 for name in kept)


@pytest.mark.req("NFR-QUAL-3", "TQ-4")
@pytest.mark.parametrize("reason", REASONS)
@pytest.mark.parametrize("tool", ["recommend_videos", "analyse_engagement"])
async def test_any_transient_source_error_is_partial(tmp_path, tool, reason):
    async with server(tmp_path, {"subscriptions.list": reason}) as client:
        result = await client.call_tool(tool, {"max_results": 3} if tool == "recommend_videos" else {})
    assert not result.isError, _text(result)
    assert "Subscriptions could not be loaded." in result.structuredContent["warnings"]


@pytest.mark.req("NFR-QUAL-3", "FR-7.5")
@pytest.mark.parametrize("tool", ["recommend_videos", "analyse_engagement"])
async def test_quota_exhaustion_is_not_hidden_as_a_partial_result(tmp_path, tool):
    async with server(tmp_path, {"subscriptions.list": "quotaExceeded"}) as client:
        result = await client.call_tool(tool, {"max_results": 3} if tool == "recommend_videos" else {})
    assert result.isError
    assert _text(result).startswith("QUOTA_EXCEEDED: ")
