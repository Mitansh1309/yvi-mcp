"""Feature edge cases through MCP and the offline YouTube fixture (TQ-4)."""

import json
from contextlib import asynccontextmanager
from importlib.resources import files

import pytest
from mcp.shared.memory import create_connected_server_and_client_session

from yvi_mcp.server.app import create_app
from yvi_mcp.server.context import build_context
from yvi_mcp.transports.fixture import FixtureTransport

pytestmark = pytest.mark.anyio

_SEED = "LA000000001"
_HIDDEN_CHANNEL = f"UCLA{2:020d}"


@pytest.fixture
def corpus():
    data = files("yvi_mcp").joinpath("data", "corpus.json")
    return json.loads(data.read_text(encoding="utf-8"))


@asynccontextmanager
async def _client_with_corpus(settings, corpus):
    ctx = build_context(settings, base_transport=FixtureTransport(corpus=corpus, fail={}))
    try:
        app = create_app(settings, ctx)
        async with create_connected_server_and_client_session(app._mcp_server) as client:
            yield client, ctx
    finally:
        ctx.ledger.close()


@pytest.mark.req("TQ-4", "FR-1.1", "IR-4")
@pytest.mark.parametrize("seed", ["DELETED0001", "PRIVATE0001"])
async def test_missing_seed_reports_not_found_without_searching(mcp_client, mcp_app, seed):
    result = await mcp_client.call_tool("find_similar_videos", {"video_ref": seed})

    assert result.isError
    assert result.content[0].text.startswith("NOT_FOUND: ")
    assert "Next step:" in result.content[0].text
    assert mcp_app.yvi_context.ledger.usage()["search"] == 0


@pytest.mark.req("TQ-4", "FR-1.8")
async def test_seed_with_missing_tags_still_returns_ranked_results(mcp_client):
    result = await mcp_client.call_tool("find_similar_videos", {"video_ref": "NOTAGS00001", "max_results": 3})

    assert not result.isError, result.content
    data = result.structuredContent
    assert data["seed"]["id"] == "NOTAGS00001"
    assert data["limited_metadata"] is True
    assert data["items"] and all(row["video"]["id"] != "NOTAGS00001" for row in data["items"])
    assert any("Limited seed metadata" in warning for warning in data["warnings"])
    assert "Limited seed metadata" in data["summary"]


@pytest.mark.req("TQ-4", "FR-1.9")
async def test_seed_with_no_matching_vocabulary_returns_an_empty_result(settings_fixture, corpus):
    empty = corpus["channels"][f"UCXX{3:020d}"]
    corpus["videos"][_SEED]["snippet"].update(
        title="qzxvoixel nebsynthex",
        description="xqargelavo",
        tags=["qzxvoixel"],
        channelId=empty["id"],
        channelTitle=empty["snippet"]["title"],
    )
    async with _client_with_corpus(settings_fixture, corpus) as (client, ctx):
        result = await client.call_tool("find_similar_videos", {"video_ref": _SEED})
        assert 1 <= ctx.ledger.usage()["search"] <= 3

    assert not result.isError, result.content
    data = result.structuredContent
    assert data["items"] == [] and data["candidates_considered"] == 0
    assert data["warnings"] == ["Only 0 of 10 requested results qualified."]
    assert "No videos" in data["summary"] and data["warnings"][0] in data["summary"]


@pytest.mark.req("TQ-4", "FR-2.6")
async def test_channel_with_no_uploads_still_finds_a_metadata_match(mcp_client):
    result = await mcp_client.call_tool(
        "find_similar_channels", {"channel_ref": "@empty_channel", "max_results": 1}
    )

    assert not result.isError, result.content
    data = result.structuredContent
    assert data["seed"]["video_count"] == 0
    (row,) = data["items"]
    assert row["channel"]["id"] != data["seed"]["id"]
    assert row["reasons"]
    assert any("No recent public uploads" in warning for warning in data["warnings"])
    assert "No recent public uploads" in data["summary"]


@pytest.mark.req("TQ-4", "FR-2.6")
async def test_hidden_count_is_omitted_from_channel_results(settings_fixture, corpus):
    corpus["channels"][_HIDDEN_CHANNEL]["statistics"].update(
        hiddenSubscriberCount=True, subscriberCount="123456789"
    )
    async with _client_with_corpus(settings_fixture, corpus) as (client, _):
        result = await client.call_tool(
            "find_similar_channels", {"channel_ref": "@la_channel1", "max_results": 5}
        )

    assert not result.isError, result.content
    data = result.structuredContent
    (channel,) = [row["channel"] for row in data["items"] if row["channel"]["id"] == _HIDDEN_CHANNEL]
    assert channel["hidden_subscriber_count"] is True and channel["subscriber_count"] is None
    assert "| hidden |" in data["summary"]
    assert "123,456,789" not in data["summary"]


@pytest.mark.req("TQ-4", "FR-4.4", "FR-4.6")
async def test_empty_engagement_profile_returns_zero_observations(settings_fixture, client_for):
    settings = settings_fixture.model_copy(update={"fixture_user": "empty"})
    async with client_for(settings) as (client, _):
        result = await client.call_tool("analyse_engagement", {})

    assert not result.isError, result.content
    data = result.structuredContent
    assert data["sample_sizes"] and all(count == 0 for count in data["sample_sizes"].values())
    assert data["top_channels"] == data["top_categories"] == data["topic_categories"] == []
    assert data["duration"]["histogram"]["values"] == [0] * 6
    assert data["duration"]["mean_s"] is None
    assert data["trends"] and all(not trend["labels"] and not trend["values"] for trend in data["trends"])
    assert data["quota"]["search_calls"] == 0
