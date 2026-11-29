"""The SK-1 video-to-playlist tool chain through an MCP client (SK-1, SK-1.3).

details → similar → plan with seed_video_id → create with token → analyse, checking that each step's output
feeds the next and that the report has every SK-1.3 field.
"""

import pytest

from yvi_mcp.server.schemas import (
    CreateResult,
    PlanResult,
    PlaylistAnalysis,
    SearchResult,
    SimilarVideosResult,
    VideoDetailsResult,
)

pytestmark = pytest.mark.anyio

SEED = "LA000000001"


async def _call(client, tool, args, model):
    result = await client.call_tool(tool, args)
    assert result.isError is False, (tool, result.content)
    return model.model_validate(result.structuredContent)


@pytest.mark.req("SK-1", "SK-1.3")
async def test_video_to_playlist_tool_chain(mcp_client):
    # 1. Summarise the seed from its metadata.
    details = await _call(mcp_client, "get_video_details", {"refs": [SEED]}, VideoDetailsResult)
    assert details.errors == []
    seed = details.videos[0]
    assert seed.id == SEED and seed.title

    # 2. Similar videos for the same seed.
    similar = await _call(
        mcp_client, "find_similar_videos", {"video_ref": SEED, "max_results": 50}, SimilarVideosResult
    )
    assert similar.seed.id == SEED and similar.items
    similar_ids = {item.video.id for item in similar.items}

    # 3. Plan with the seed, the agreed defaults (seed language, 15-minute maximum) and a 1 hour total.
    plan = await _call(
        mcp_client,
        "plan_playlist",
        {
            "seed_video_id": SEED,
            "topic": "linear algebra",
            "total_duration_minutes": 60,
            "max_video_minutes": 15,
            "language": "en",
        },
        PlanResult,
    )
    plan_ids = [item.video.id for item in plan.items]
    assert plan_ids and SEED not in plan_ids
    assert all(check.passed for check in plan.checks)
    search = await _call(
        mcp_client,
        "search_videos",
        {"query": "linear algebra", "max_results": 50, "language": "en", "max_duration_minutes": 15},
        SearchResult,
    )
    found = similar_ids | {item.video.id for item in search.items}
    # Every planned video is one the user could also reach from step 2 or a plain search.
    assert set(plan_ids) <= found

    # 4. Create with the plan's token (the user said yes).
    created = await _call(
        mcp_client,
        "create_playlist",
        {"plan_id": plan.plan_id, "confirmation_token": plan.confirmation_token},
        CreateResult,
    )
    assert created.status == "created" and created.privacy_status == "private"
    assert created.inserted == len(plan_ids)

    # 5. Report: the analysis matches the plan and has every SK-1.3 field.
    report = await _call(mcp_client, "analyse_playlist", {"plan_id": plan.plan_id}, PlaylistAnalysis)
    assert report.count == len(plan_ids)
    assert report.total_duration_s == plan.total_duration_s
    assert report.distinct_channels == len({item.video.channel_id for item in plan.items})
    assert report.category_mix and sum(report.category_mix.values()) == pytest.approx(100)
    assert report.mean_duration_s == pytest.approx(plan.total_duration_s / len(plan_ids))
    assert report.max_duration_s == max(item.video.duration_s for item in plan.items) <= 15 * 60
    assert report.constraint_checks == plan.checks

    # The created playlist itself gives the same numbers.
    live = await _call(mcp_client, "analyse_playlist", {"playlist_ref": created.url}, PlaylistAnalysis)
    assert (live.count, live.total_duration_s, live.distinct_channels, live.category_mix) == (
        report.count,
        report.total_duration_s,
        report.distinct_channels,
        report.category_mix,
    )
