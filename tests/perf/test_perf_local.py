"""Measure the SRS latency and memory limits in fixture mode."""

import math
import os
import time

import anyio
import psutil
import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from yvi_mcp.server.context import build_context
from yvi_mcp.services.playlist_planner import select
from yvi_mcp.services.similar_videos import _document, _ranked_videos

pytestmark = pytest.mark.anyio

_DETAILS = {"refs": ["LA000000001"]}
_READ_CALLS = 20


@pytest.fixture
def time_slack():
    # Capture before settings_fixture clears YVI_* variables to isolate tests from the local .env.
    return float(os.environ.get("YVI_PERF_SLACK", "1"))


@pytest.mark.req("NFR-PERF-1")
async def test_cached_read_tool_p95(time_slack, mcp_client):
    warm = await mcp_client.call_tool("get_video_details", _DETAILS)
    assert not warm.isError and warm.structuredContent["videos"]

    elapsed = []
    for _ in range(_READ_CALLS):
        start = time.perf_counter()
        result = await mcp_client.call_tool("get_video_details", _DETAILS)
        elapsed.append(time.perf_counter() - start)
        assert not result.isError
        quota = result.structuredContent["quota"]
        assert quota["units"] == quota["search_calls"] == 0 and quota["cache_hits"] > 0

    p95 = sorted(elapsed)[math.ceil(0.95 * len(elapsed)) - 1]
    assert p95 <= 1.0 * time_slack, f"cached read p95 took {p95:.3f}s"


@pytest.mark.req("NFR-PERF-3")
async def test_cold_engagement_over_1000_video_observations(time_slack, settings_fixture, client_for):
    settings = settings_fixture.model_copy(update={"fixture_user": "big"})
    async with client_for(settings) as (client, ctx):
        assert ctx.ledger.usage() == {"search": 0, "units": 0}
        start = time.perf_counter()
        result = await client.call_tool("analyse_engagement", {})
        elapsed = time.perf_counter() - start

    assert not result.isError
    assert result.structuredContent["sample_sizes"]["videos_with_metadata"] == 1000
    assert elapsed <= 15.0 * time_slack, f"cold engagement took {elapsed:.3f}s"


@pytest.fixture
def candidate_videos(settings_fixture):
    ctx = build_context(settings_fixture.model_copy(update={"fixture_user": "big"}))
    candidates = ctx.provider.videos([f"BG{number:09d}" for number in range(1, 201)])
    assert len(candidates) == 200
    return ctx, candidates


@pytest.mark.req("NFR-PERF-4")
def test_similarity_scores_200_candidates(time_slack, candidate_videos):
    ctx, candidates = candidate_videos
    (seed,) = ctx.provider.videos(["LA000000001"])
    ctx.category_name(seed.category_id)
    seed_doc = _document(seed)
    start = time.perf_counter()
    rows = _ranked_videos(ctx, seed, seed_doc, candidates, max_results=10)
    elapsed = time.perf_counter() - start

    assert len(rows) == 10 and all(row.reasons for row in rows)
    assert elapsed < 0.5 * time_slack, f"similarity scoring took {elapsed:.3f}s"


@pytest.mark.req("NFR-PERF-4")
def test_playlist_selection_over_200_candidates(time_slack, candidate_videos):
    _, candidates = candidate_videos
    durations = [video.duration_s for video in candidates]
    relevance = [(index % 31 + 1) / 31 for index in range(len(candidates))]
    ids = [video.id for video in candidates]
    start = time.perf_counter()
    selected = select(durations, relevance, ids, 32_400, 36_000, max_items=50)
    elapsed = time.perf_counter() - start

    assert selected and len(selected) <= 50
    assert 32_400 <= sum(durations[index] for index in selected) <= 36_000
    assert elapsed < 0.5 * time_slack, f"playlist selection took {elapsed:.3f}s"


@pytest.mark.req("NFR-PERF-5")
async def test_stdio_startup_and_server_resident_memory(time_slack, tmp_path):
    env = {name: value for name, value in os.environ.items() if not name.startswith("YVI_")}
    env.update(
        YVI_MODE="fixture",
        YVI_FIXTURE_USER="default",
        YVI_FIXTURE_AUTH="ok",
        YVI_READ_ONLY="true",
        YVI_DATA_DIR=str(tmp_path),
        YVI_LOG_FILE=str(tmp_path / "server.log"),
        YVI_BUDGET_UNITS="500",
        UV_NO_SYNC="true",
    )
    params = StdioServerParameters(command="uv", args=["run", "yvi-mcp", "serve"], env=env)
    runner = psutil.Process()
    previous_children = {process.pid for process in runner.children(recursive=True)}
    started = time.perf_counter()
    async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
        with anyio.fail_after(3 * time_slack):
            await session.initialize()
        startup = time.perf_counter() - started
        assert startup <= 3.0 * time_slack, f"stdio server initialized in {startup:.3f}s"

        for _ in range(_READ_CALLS):
            result = await session.call_tool("get_video_details", _DETAILS)
            assert not result.isError and result.structuredContent["videos"]

        # uv may either exec the server or spawn it. Measure the largest process in the new subtree.
        server_children = [
            process for process in runner.children(recursive=True) if process.pid not in previous_children
        ]
        assert server_children, "could not locate the stdio server for RSS sampling"
        rss = max(process.memory_info().rss for process in server_children)
        assert rss < 300_000_000, f"stdio server reached {rss / 1_000_000:.1f} MB RSS"
