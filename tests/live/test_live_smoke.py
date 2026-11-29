"""Live smoke: one call of each core read tool against the real API, 5 searches in total (TQ-5)."""

# Owner: PK, Day 7

import pytest

from yvi_mcp.server.schemas import (
    QuotaStatus,
    ResolveResult,
    SearchResult,
    SimilarVideosResult,
    VideoDetailsResult,
)

pytestmark = [pytest.mark.live, pytest.mark.anyio]


async def _ok(client, name, args):
    result = await client.call_tool(name, args)
    assert result.isError is False, result.content
    return result.structuredContent


@pytest.mark.req("TQ-5", "FR-8.4")
async def test_get_video_details(live_client, live_settings):
    async with live_client() as client:
        data = VideoDetailsResult.model_validate(
            await _ok(client, "get_video_details", {"refs": [live_settings.live_video_id]})
        )
    [video] = data.videos
    assert video.id == live_settings.live_video_id
    assert video.title and video.channel_id.startswith("UC") and video.duration_s > 0
    assert data.quota.search_calls == 0 and data.quota.units >= 1
    assert "youtube.com" in data.summary


@pytest.mark.req("TQ-5", "FR-8.1")
async def test_resolve_handle(live_client):
    async with live_client() as client:
        data = ResolveResult.model_validate(await _ok(client, "resolve_input", {"ref": "@YouTube"}))
    assert data.kind == "channel" and data.via == "handle"
    assert data.id and data.id.startswith("UC") and len(data.id) == 24
    assert data.quota.search_calls == 0


@pytest.mark.req("TQ-5")
async def test_search_videos(live_client):
    async with live_client() as client:
        data = SearchResult.model_validate(
            await _ok(client, "search_videos", {"query": "linear algebra", "max_results": 5})
        )
    assert 1 <= len(data.items) <= 5
    assert data.quota.search_calls == 1


@pytest.mark.req("TQ-5", "FR-1.1")
async def test_find_similar_videos(live_client, live_settings):
    async with live_client() as client:
        data = SimilarVideosResult.model_validate(
            await _ok(
                client, "find_similar_videos", {"video_ref": live_settings.live_video_id, "max_results": 5}
            )
        )
    assert data.seed.id == live_settings.live_video_id
    assert len(data.items) <= 5
    assert all(item.video.id != live_settings.live_video_id for item in data.items)
    assert data.quota.search_calls <= 3


@pytest.mark.req("TQ-5", "FR-7.1", "NFR-BR-2")
async def test_quota_status_shows_the_run_within_budget(live_client, live_ctx, live_settings):
    async with live_client() as client:
        data = QuotaStatus.model_validate(await _ok(client, "get_quota_status", {}))
    buckets = {b.name: b for b in data.buckets}
    assert buckets["units"].budget == live_settings.budget_units
    assert buckets["units"].used == live_ctx.ledger.usage()["units"]
    assert 0 < buckets["units"].used <= live_settings.budget_units
    if "search" in buckets:  # buckets model
        assert buckets["search"].budget == live_settings.budget_search
        assert buckets["search"].used <= live_settings.budget_search
