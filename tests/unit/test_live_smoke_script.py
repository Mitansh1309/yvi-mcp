"""scripts/live_smoke.py: percentiles, budget and data-dir choice, no key (TQ-5)."""

# Owner: PK, Day 7

import argparse
import importlib.util
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _load():
    spec = importlib.util.spec_from_file_location("live_smoke", ROOT / "scripts" / "live_smoke.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["live_smoke"] = module
    spec.loader.exec_module(module)
    return module


live_smoke = _load()


@pytest.fixture
def clean_env(monkeypatch, tmp_path):
    for name in list(os.environ):
        if name.startswith("YVI_"):
            monkeypatch.delenv(name)
    monkeypatch.chdir(tmp_path)  # no .env here


@pytest.mark.req("TQ-5")
def test_percentile_nearest_rank():
    assert live_smoke.percentile([30.0, 10.0, 20.0], 50) == 20.0
    assert live_smoke.percentile([30.0, 10.0, 20.0], 95) == 30.0
    assert live_smoke.percentile([5.0], 95) == 5.0


@pytest.mark.req("TQ-5", "NFR-BR-2")
def test_settings_use_the_run_budget_and_a_temp_dir(clean_env, monkeypatch, tmp_path):
    monkeypatch.setenv("YVI_API_KEY", "test-key")
    args = argparse.Namespace(oauth=False, perf=False, budget_search=5, budget_units=500)
    settings = live_smoke.build_settings(args)
    assert settings.mode == "live" and settings.read_only is True
    assert (settings.budget_search, settings.budget_units) == (5, 500)
    assert settings.data_dir.name.startswith("yvi-live-")


@pytest.mark.req("TQ-5")
def test_no_key_stops_before_any_call(clean_env):
    with pytest.raises(SystemExit, match="YVI_API_KEY is not set"):
        live_smoke.main([])


@pytest.mark.req("TQ-5", "NFR-PERF-2", "NFR-BR-2")
def test_perf_defaults_to_the_day_10_budget_and_your_data_dir(clean_env, monkeypatch):
    monkeypatch.setenv("YVI_API_KEY", "test-key")
    args = argparse.Namespace(oauth=True, perf=True, budget_search=None, budget_units=None)
    settings = live_smoke.build_settings(args)
    assert (settings.budget_search, settings.budget_units) == live_smoke.PERF_BUDGET == (30, 3000)
    assert not settings.data_dir.name.startswith("yvi-live-")  # signed-in runs use the normal data dir
    smoke = argparse.Namespace(oauth=False, perf=False, budget_search=None, budget_units=None)
    assert (
        live_smoke.build_settings(smoke).budget_search,
        live_smoke.build_settings(smoke).budget_units,
    ) == (
        5,
        500,
    )


@pytest.mark.req("TQ-5", "NFR-PERF-2")
def test_perf_needs_oauth_and_at_least_one_run(clean_env):
    with pytest.raises(SystemExit):
        live_smoke.main(["--perf"])
    with pytest.raises(SystemExit):
        live_smoke.main(["--oauth", "--perf", "--runs", "0"])


@pytest.mark.req("NFR-PERF-2")
def test_perf_tools_are_the_four_heavy_tools_and_one_run_fits_half_the_budget():
    names = [name for name, _ in live_smoke.perf_calls("LA000000001")]
    assert names == ["find_similar_videos", "find_similar_channels", "recommend_videos", "plan_playlist"]
    assert live_smoke.PERF_SEARCHES_PER_RUN <= live_smoke.PERF_BUDGET[0] // 2


@pytest.mark.anyio
@pytest.mark.req("NFR-PERF-2", "TQ-5")
async def test_every_perf_run_starts_with_a_cold_cache(settings_fixture, client_for, monkeypatch):
    monkeypatch.setattr(live_smoke, "PERF_CHANNEL", "@la_channel1")
    settings = settings_fixture.model_copy(update={"live_video_id": "LA000000001"})
    async with client_for(settings) as (client, _ctx):
        registered = {tool.name for tool in (await client.list_tools()).tools}
        rows = await live_smoke.run_perf(client, settings, 2, registered)
    by_name = {row.name: row for row in rows}
    heavy = [name for name, _ in live_smoke.perf_calls("LA000000001")]
    assert [row.name for row in rows] == [*heavy, "analyse_engagement", "get_quota_status"]
    for name in heavy:
        row = by_name[name]
        assert row.status == "ok" and len(row.times) == 2
        assert not row.cache_hit, f"{name} was served from the cache"
    assert by_name["analyse_engagement"].status == "ok" and len(by_name["analyse_engagement"].times) == 1
    # A cold second run searches again; a warm one would cost 0 searches.
    searching = [by_name[n].searches for n in heavy if by_name[n].searches]
    assert searching and all(s % 2 == 0 for s in searching)


@pytest.mark.req("NFR-PERF-2")
def test_perf_calls_use_default_parameters():
    """NFR-PERF-2 is stated for default parameters: give only each tool's required input."""
    args = dict(live_smoke.perf_calls("LA000000001"))
    assert args == {
        "find_similar_videos": {"video_ref": "LA000000001"},
        "find_similar_channels": {"channel_ref": live_smoke.PERF_CHANNEL},
        "recommend_videos": {},
        "plan_playlist": {"request": live_smoke.PLAN_REQUEST},
    }
