from datetime import UTC, datetime, timedelta

import pytest

from yvi_mcp.config import Settings, load_quota_config
from yvi_mcp.providers.base import FixedClock
from yvi_mcp.quota.costs import bucket_and_cost
from yvi_mcp.quota.ledger import Ledger
from yvi_mcp.runtime import CallInfo, current_call

NOON_UTC = datetime(2026, 11, 20, 12, 0, tzinfo=UTC)  # 04:00 in Los Angeles (PST)


def make(tmp_path, at=NOON_UTC, model=None, **settings_kw):
    settings = Settings(_env_file=None, mode="fixture", data_dir=tmp_path, quota_model=model, **settings_kw)
    clock = FixedClock(at)
    return Ledger(settings, clock=clock), clock


@pytest.mark.req("FR-7.1", "CON-3")
def test_bucket_and_cost_in_both_models():
    buckets, units = load_quota_config("buckets"), load_quota_config("units")
    assert bucket_and_cost("search.list", buckets) == ("search", 1)
    assert bucket_and_cost("videos.list", buckets) == ("units", 1)
    assert bucket_and_cost("playlistItems.insert", buckets) == ("units", 50)
    assert bucket_and_cost("search.list", units) == ("units", 100)
    assert bucket_and_cost("videos.list") == ("units", 1)  # default config
    with pytest.raises(ValueError):
        bucket_and_cost("videos.delete", buckets)


@pytest.mark.req("FR-7.1")
def test_record_and_usage_buckets_model(tmp_path):
    ledger, _ = make(tmp_path)
    assert ledger.usage() == {"units": 0, "search": 0}
    ledger.record("videos.list", 1, "units", "ok")
    ledger.record("search.list", 1, "search", "ok")
    ledger.record("videos.list", 0, "units", "cache_hit", cache_hit=True)
    assert ledger.usage() == {"units": 1, "search": 1}


@pytest.mark.req("FR-7.1", "CON-3")
def test_units_model_charges_units_only(tmp_path):
    ledger, _ = make(tmp_path, model="units")
    ledger.record("search.list", 100, "units", "ok")
    assert ledger.usage() == {"units": 100}
    assert ledger.remaining("units") == 10000 - 1000 - 100


@pytest.mark.req("FR-7.1")
def test_rows_are_attributed_to_current_call(tmp_path):
    ledger, _ = make(tmp_path)
    token = current_call.set(CallInfo(tool_name="find_similar_videos", call_id="c1"))
    try:
        ledger.record("search.list", 1, "search", "ok")
        ledger.record("videos.list", 1, "units", "ok")
        ledger.record("videos.list", 0, "units", "cache_hit", cache_hit=True)
    finally:
        current_call.reset(token)
    ledger.record("videos.list", 1, "units", "ok")  # outside any call
    assert ledger.usage_for_call("c1") == {"units": 1, "search_calls": 1, "cache_hits": 1}
    row = ledger.conn.execute("SELECT tool_name, call_id FROM ledger WHERE id = 1").fetchone()
    assert row == ("find_similar_videos", "c1")
    assert ledger.conn.execute("SELECT call_id FROM ledger WHERE id = 4").fetchone() == (None,)
    assert ledger.usage_for_call("missing") == {"units": 0, "search_calls": 0, "cache_hits": 0}


@pytest.mark.req("AS-6", "FR-7.4")
def test_day_boundary_pacific(tmp_path):
    # 2026-11-20 07:59 UTC = 23:59 PST on the 19th; 08:00 UTC = 00:00 PST on the 20th
    ledger, clock = make(tmp_path, at=datetime(2026, 11, 20, 7, 59, tzinfo=UTC))
    assert ledger.quota_day() == "2026-11-19"
    ledger.record("videos.list", 5, "units", "ok")
    clock.advance(timedelta(minutes=1))
    assert ledger.quota_day() == "2026-11-20"
    assert ledger.usage() == {"units": 0, "search": 0}  # new day starts empty
    assert ledger.usage("2026-11-19") == {"units": 5, "search": 0}


@pytest.mark.req("AS-6")
def test_day_boundary_across_dst_change(tmp_path):
    # DST ends 2026-11-01 02:00 PDT. Before: midnight is 07:00 UTC. After: midnight is 08:00 UTC.
    ledger, clock = make(tmp_path, at=datetime(2026, 11, 1, 6, 59, tzinfo=UTC))
    assert ledger.quota_day() == "2026-10-31"
    clock.set(datetime(2026, 11, 1, 7, 0, tzinfo=UTC))
    assert ledger.quota_day() == "2026-11-01"  # PDT midnight
    assert ledger.resets_at() == datetime(2026, 11, 2, 8, 0, tzinfo=UTC)  # next midnight is PST
    clock.set(datetime(2026, 11, 2, 7, 59, tzinfo=UTC))
    assert ledger.quota_day() == "2026-11-01"
    clock.set(datetime(2026, 11, 2, 8, 0, tzinfo=UTC))
    assert ledger.quota_day() == "2026-11-02"


@pytest.mark.req("FR-7.6", "AS-6")
def test_resets_at_is_next_pacific_midnight(tmp_path):
    ledger, _ = make(tmp_path)  # 2026-11-20 04:00 PST
    assert ledger.resets_at() == datetime(2026, 11, 21, 8, 0, tzinfo=UTC)  # 13:30 IST


@pytest.mark.req("FR-7.3", "FR-7.4")
def test_remaining_subtracts_reserve_and_budget(tmp_path):
    ledger, _ = make(tmp_path)
    assert ledger.reserved("search") == 10 and ledger.reserved("units") == 1000
    assert ledger.remaining("search") == 90
    ledger.record("search.list", 1, "search", "ok")
    assert ledger.remaining("search") == 89

    small, _ = make(tmp_path / "b", budget_search=5, budget_units=500)
    assert small.reserved("search") == 0  # 10% of 5 rounds down, so live tests can use all 5
    assert small.remaining("search") == 5 and small.remaining("units") == 450


@pytest.mark.req("FR-7.6")
def test_top_calls_ordering(tmp_path):
    ledger, _ = make(tmp_path)
    ledger.record("videos.list", 40, "units", "ok", tool_name="recommend_videos", call_id="b")
    ledger.record("search.list", 3, "search", "ok", tool_name="find_similar_videos", call_id="a")
    ledger.record("videos.list", 10, "units", "ok", tool_name="find_similar_videos", call_id="a")
    ledger.record("videos.list", 40, "units", "ok", tool_name="analyse_engagement", call_id="c")
    ledger.record("videos.list", 1, "units", "ok")  # no call id: ignored
    top = ledger.top_calls()
    assert [c["call_id"] for c in top] == ["a", "b", "c"]  # 3 searches outweigh 40 units; ties by id
    assert top[0] == {"tool_name": "find_similar_videos", "call_id": "a", "units": 10, "search_calls": 3}
    assert len(ledger.top_calls(2)) == 2 and ledger.top_calls(0) == []


@pytest.mark.req("FR-7.5")
def test_exhausted_flag_is_per_day_and_bucket(tmp_path):
    ledger, clock = make(tmp_path)
    assert not ledger.is_exhausted("search")
    ledger.mark_exhausted("search")
    ledger.mark_exhausted("search")  # idempotent
    assert ledger.is_exhausted("search") and not ledger.is_exhausted("units")
    assert ledger.remaining("search") == 0
    clock.advance(timedelta(days=1))
    assert not ledger.is_exhausted("search")


@pytest.mark.req("TBD-3")
def test_persists_in_data_dir_with_wal(tmp_path):
    ledger, _ = make(tmp_path)
    ledger.record("videos.list", 7, "units", "ok")
    assert (tmp_path / "yvi.sqlite3").exists()
    assert ledger.conn.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
    ledger.close()
    again, _ = make(tmp_path)
    assert again.usage()["units"] == 7
    again.close()
