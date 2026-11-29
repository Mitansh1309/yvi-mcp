"""recommend_videos through MCP (FR-3 tool, IR-2, IR-6)."""

# Owner: MS, Day 7

import pytest

from yvi_mcp.config import Settings
from yvi_mcp.server.context import build_context
from yvi_mcp.server.schemas import RecommendationsResult
from yvi_mcp.services.recommendations import recommend_videos

pytestmark = pytest.mark.anyio


def _settings(tmp_path, **kw):
    return Settings(_env_file=None, mode="fixture", data_dir=tmp_path, **kw)


@pytest.mark.req("FR-3.1", "FR-3.5", "IR-2", "IR-6")
async def test_tool_matches_the_service_with_reasons(mcp_client, settings_fixture, tmp_path_factory):
    result = await mcp_client.call_tool("recommend_videos", {"max_results": 5})
    assert result.isError is False, result.content
    data = RecommendationsResult.model_validate(result.structuredContent)
    other = settings_fixture.model_copy(update={"data_dir": tmp_path_factory.mktemp("service")})
    expected = recommend_videos(build_context(other), max_results=5)
    assert [i.video.id for i in data.items] == [i.video.id for i in expected.items]
    assert len(data.items) == 5 and all(i.reasons for i in data.items)
    assert data.cold_start is False and data.profile_counts == expected.profile_counts
    assert data.summary.startswith("Data from YouTube")
    assert "| # | Title | Channel | Length | Published | Link | Why |" in data.summary
    assert data.summary.count("https://www.youtube.com/watch?v=") == 5
    assert "Profile built from:" in data.summary
    assert data.quota.search_calls <= 3


@pytest.mark.req("FR-3.7", "FR-3.8")
async def test_no_sources_is_a_cold_start(mcp_client):
    result = await mcp_client.call_tool("recommend_videos", {"include_sources": []})
    assert result.isError is False, result.content
    data = RecommendationsResult.model_validate(result.structuredContent)
    assert data.cold_start is True and data.items == []
    assert "Not enough activity to personalise yet" in data.summary and "search_videos" in data.summary
    assert data.quota.units == 0 and data.quota.search_calls == 0


@pytest.mark.req("FR-3.7")
async def test_cold_start_suggests_search(client_for, tmp_path):
    async with client_for(_settings(tmp_path, fixture_user="empty")) as (client, _):
        result = await client.call_tool("recommend_videos", {})
    assert result.isError is False, result.content
    data = RecommendationsResult.model_validate(result.structuredContent)
    assert data.cold_start is True and data.items == []
    assert "Not enough activity to personalise yet" in data.summary and "search_videos" in data.summary


@pytest.mark.req("FR-3.1", "IR-4")
async def test_signed_out_is_auth_required(client_for, tmp_path):
    async with client_for(_settings(tmp_path, fixture_auth="none")) as (client, ctx):
        result = await client.call_tool("recommend_videos", {})
    assert result.isError is True and result.content[0].text.startswith("AUTH_REQUIRED: ")
    assert ctx.ledger.usage()["units"] == 0  # refused before any request


@pytest.mark.req("FR-3.1", "IR-4")
@pytest.mark.parametrize("args", [{"max_results": 0}, {"max_results": 51}, {"include_sources": ["history"]}])
async def test_bad_input_is_refused(mcp_client, args):
    result = await mcp_client.call_tool("recommend_videos", args)
    assert result.isError is True
