"""analyse_playlist through MCP (SK-1.3 tool, IR-2)."""

# Owner: MS, Day 7

import pytest

from yvi_mcp.server.schemas import CreateResult, PlanResult, PlaylistAnalysis

pytestmark = pytest.mark.anyio

REQUEST = "1 hour of linear algebra, max 15 minutes per video"


async def _plan(client) -> PlanResult:
    result = await client.call_tool("plan_playlist", {"request": REQUEST})
    assert result.isError is False, result.content
    return PlanResult.model_validate(result.structuredContent)


def _assert_metrics(data: PlaylistAnalysis, plan: PlanResult) -> None:
    durations = [item.video.duration_s for item in plan.items]
    assert data.count == len(plan.items)
    assert data.total_duration_s == sum(durations) == plan.total_duration_s
    assert data.max_duration_s == max(durations)
    assert data.distinct_channels == len({item.video.channel_id for item in plan.items})
    assert abs(sum(data.category_mix.values()) - 100) < 0.5


@pytest.mark.req("SK-1.3", "IR-2")
async def test_from_a_plan(mcp_client):
    plan = await _plan(mcp_client)
    result = await mcp_client.call_tool("analyse_playlist", {"plan_id": plan.plan_id})
    assert result.isError is False, result.content
    data = PlaylistAnalysis.model_validate(result.structuredContent)
    _assert_metrics(data, plan)
    assert data.constraint_checks == plan.checks  # copied from the plan
    s = data.summary
    assert s.startswith("Data from YouTube") and "| Metric | Value |" in s
    assert f"| Videos | {data.count} |" in s and "Category mix:" in s
    assert "| Check | Result | Detail |" in s
    assert data.quota.units == 0  # computed from the plan, no API calls


@pytest.mark.req("SK-1.3", "IR-2")
async def test_from_a_created_playlist(client_for, settings_fixture):
    async with client_for(settings_fixture) as (client, _):
        plan = await _plan(client)
        args = {"plan_id": plan.plan_id, "confirmation_token": plan.confirmation_token}
        created = CreateResult.model_validate(
            (await client.call_tool("create_playlist", args)).structuredContent
        )
        result = await client.call_tool("analyse_playlist", {"playlist_ref": created.url})
    assert result.isError is False, result.content
    data = PlaylistAnalysis.model_validate(result.structuredContent)
    _assert_metrics(data, plan)
    assert data.constraint_checks is None
    assert "| Check |" not in data.summary
    assert data.quota.units <= 3


@pytest.mark.req("SK-1.3", "IR-4")
@pytest.mark.parametrize("args", [{}, {"plan_id": "x", "playlist_ref": "PLabc"}])
async def test_exactly_one_input(mcp_client, args):
    result = await mcp_client.call_tool("analyse_playlist", args)
    assert result.isError is True and result.content[0].text.startswith("INVALID_INPUT: ")
