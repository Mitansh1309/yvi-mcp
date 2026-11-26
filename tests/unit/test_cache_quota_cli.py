import pytest
from typer.testing import CliRunner

from yvi_mcp.cache.store import CacheStore, make_key
from yvi_mcp.cli import app
from yvi_mcp.config import Settings
from yvi_mcp.quota.ledger import Ledger
from yvi_mcp.runtime import CallInfo, current_call

runner = CliRunner()


@pytest.fixture
def settings(tmp_path, monkeypatch):
    """Point the CLI (which reads the environment) at a temp data dir in fixture mode."""
    monkeypatch.setenv("YVI_MODE", "fixture")
    monkeypatch.setenv("YVI_DATA_DIR", str(tmp_path))
    return Settings(_env_file=None, mode="fixture", data_dir=tmp_path)


def _fill(settings: Settings) -> None:
    store = CacheStore(settings)
    store.put(make_key("videos.list", {"id": "a"}, False), "videos.list", False, {"items": []})
    store.put(make_key("search.list", {"q": "a"}, False), "search.list", False, {"items": []})
    store.put(make_key("playlists.list", {"mine": "true"}, True), "playlists.list", True, {"items": []})
    store.close()


def _count(settings: Settings) -> int:
    store = CacheStore(settings)
    try:
        return store.count()
    finally:
        store.close()


@pytest.mark.req("IR-5", "NFR-SEC-6")
def test_cache_clear_prints_rows_removed(settings):
    _fill(settings)
    result = runner.invoke(app, ["cache", "clear"])
    assert result.exit_code == 0, result.output
    assert result.output.strip() == "Removed 3 cached responses."
    assert _count(settings) == 0
    assert runner.invoke(app, ["cache", "clear"]).output.strip() == "Removed 0 cached responses."


@pytest.mark.req("IR-5", "NFR-SEC-6")
def test_cache_clear_user_only(settings):
    _fill(settings)
    result = runner.invoke(app, ["cache", "clear", "--user-only"])
    assert result.exit_code == 0, result.output
    assert result.output.strip() == "Removed 1 cached personal response."
    assert _count(settings) == 2


@pytest.mark.req("IR-5", "FR-7.6")
def test_quota_status_prints_the_tool_table(settings):
    ledger = Ledger(settings)
    token = current_call.set(CallInfo(tool_name="search_videos", call_id="c1"))
    try:
        ledger.record("search.list", 1, "search", "ok")
        ledger.record("videos.list", 1, "units", "ok")
    finally:
        current_call.reset(token)
    ledger.close()
    result = runner.invoke(app, ["quota", "status"])
    assert result.exit_code == 0, result.output
    out = result.output
    assert "| Bucket | Used | Remaining | Reserve | Budget | Daily limit |" in out
    assert "| units | 1 | 8,999 | 1,000 | 10,000 | 10,000 |" in out
    assert "| search | 1 | 89 | 10 | 100 | 100 |" in out
    assert "Resets at" in out and "midnight Pacific" in out
    assert "search_videos: 1 units, 1 searches" in out


@pytest.mark.req("FR-6.5", "NFR-SEC-6")
def test_logout_purges_personal_cache(settings):
    from yvi_mcp.auth.cli import purge_user_cache

    _fill(settings)
    assert purge_user_cache(settings) == 1
    assert _count(settings) == 2


@pytest.mark.req("FR-6.5", "IR-5")
def test_fixture_logout_reports_purged_items(settings, monkeypatch):
    monkeypatch.setenv("YVI_FIXTURE_AUTH", "ok")
    _fill(settings)
    result = runner.invoke(app, ["auth", "logout"])
    assert result.exit_code == 0, result.output
    assert _count(settings) == 2
    assert "1 cached personal items purged" in result.output
