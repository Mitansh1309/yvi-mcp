"""analyse_engagement through MCP (FR-4 tool, IR-2)."""

# Owner: MS, Day 7

import pytest

from yvi_mcp.config import Settings
from yvi_mcp.server.context import build_context
from yvi_mcp.server.schemas import EngagementResult
from yvi_mcp.services.engagement import analyse_engagement

pytestmark = pytest.mark.anyio

PERIODS = {
    "period_a_start": "2025-01-01",
    "period_a_end": "2025-12-31",
    "period_b_start": "2026-01-01",
    "period_b_end": "2026-11-29",
}


@pytest.mark.req("FR-4.1", "FR-4.2", "FR-4.4", "IR-2", "IR-6")
async def test_tool_matches_the_service(mcp_client, settings_fixture, tmp_path_factory):
    result = await mcp_client.call_tool("analyse_engagement", {"top_k": 5})
    assert result.isError is False, result.content
    data = EngagementResult.model_validate(result.structuredContent)
    other = settings_fixture.model_copy(update={"data_dir": tmp_path_factory.mktemp("service")})
    expected = analyse_engagement(build_context(other), top_k=5)
    assert data.top_channels == expected.top_channels and data.top_categories == expected.top_categories
    assert len(data.top_channels) == 5
    s = data.summary
    assert s.startswith("Data from YouTube")
    assert "**Top channels**" in s and "| # | Channel | Videos | Share | Link |" in s
    assert s.count("https://www.youtube.com/channel/") == 5
    assert "**Top categories**" in s and all(c.name in s for c in data.top_categories)
    assert "```" in s and "█" in s and "<4" in s and ">60" in s  # text histogram
    assert "**Comparison**" not in s
    assert data.quota.search_calls == 0 and data.quota.units <= 50


@pytest.mark.req("FR-4.3", "FR-4.5", "IR-2")
async def test_comparison_and_timestamp_basis(mcp_client):
    result = await mcp_client.call_tool("analyse_engagement", PERIODS)
    assert result.isError is False, result.content
    data = EngagementResult.model_validate(result.structuredContent)
    assert data.comparison is not None
    s = data.summary
    assert (
        "**Comparison**" in s and "- Period A 2025-01-01–2025-12-31 vs period B 2026-01-01–2026-11-29." in s
    )
    assert f"{data.comparison.volume_delta:+d} items" in s
    assert "Trends are dated by" in s and "video_published_at" in s
    assert "YouTube does not say when you liked it" in s


@pytest.mark.req("FR-4.1", "FR-4.7")
async def test_no_sources_gives_empty_stats(mcp_client):
    result = await mcp_client.call_tool("analyse_engagement", {"include_sources": []})
    assert result.isError is False, result.content
    data = EngagementResult.model_validate(result.structuredContent)
    assert data.top_channels == [] and data.top_categories == [] and data.trends == []
    assert all(n == 0 for n in data.sample_sizes.values())
    assert "_No activity found in the selected sources._" in data.summary
    assert "**Top channels**" not in data.summary and "```" not in data.summary
    assert data.quota.units == 0 and data.quota.search_calls == 0


@pytest.mark.req("FR-4.1", "IR-4")
@pytest.mark.parametrize(
    "args",
    [
        {"period_a_start": "2026-02-01", "period_a_end": "2026-01-01"},  # end before start
        {"granularity": "day"},
        {"top_k": 0},
        {"include_sources": ["history"]},
    ],
)
async def test_bad_input_is_invalid(mcp_client, args):
    result = await mcp_client.call_tool("analyse_engagement", args)
    assert result.isError is True


@pytest.mark.req("FR-4.1", "IR-4")
async def test_signed_out_is_auth_required(client_for, tmp_path):
    settings = Settings(_env_file=None, mode="fixture", data_dir=tmp_path, fixture_auth="none")
    async with client_for(settings) as (client, _):
        result = await client.call_tool("analyse_engagement", {})
    assert result.isError is True and result.content[0].text.startswith("AUTH_REQUIRED: ")
