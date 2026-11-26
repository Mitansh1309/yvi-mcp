from datetime import UTC, datetime, timedelta, timezone

import pytest

from yvi_mcp.cache.store import MAX_TTL, CacheStore, make_key, ttl_for
from yvi_mcp.config import Settings
from yvi_mcp.providers.base import FixedClock

T0 = datetime(2026, 11, 23, 10, 0, tzinfo=UTC)
BODY = {"items": [{"id": "LA000000001"}]}


@pytest.fixture
def clock():
    return FixedClock(T0)


@pytest.fixture
def store(tmp_path, clock):
    s = CacheStore(Settings(_env_file=None, mode="fixture", data_dir=tmp_path), clock)
    yield s
    s.close()


@pytest.mark.req("FR-7.7")
@pytest.mark.parametrize(
    ("method", "user_scoped", "ttl"),
    [
        ("videos.list", False, timedelta(hours=24)),
        ("channels.list", False, timedelta(hours=24)),
        ("playlistItems.list", False, timedelta(hours=24)),
        ("search.list", False, timedelta(hours=6)),
        ("videoCategories.list", False, timedelta(days=7)),
        ("videos.list", True, timedelta(minutes=15)),  # myRating=like
        ("subscriptions.list", True, timedelta(minutes=15)),
    ],
)
def test_ttl_policy(method, user_scoped, ttl):
    assert ttl_for(method, user_scoped) == ttl


@pytest.mark.req("FR-7.7")
def test_entry_expires_after_its_ttl(store, clock):
    key = make_key("search.list", {"q": "pasta"}, False)
    store.put(key, "search.list", False, BODY)
    clock.advance(timedelta(hours=6) - timedelta(seconds=1))
    assert store.get(key) == BODY
    clock.advance(timedelta(seconds=1))
    assert store.get(key) is None
    assert store.count() == 0  # the expired row is deleted on read


@pytest.mark.req("FR-7.7", "NFR-SEC-6")
def test_user_scoped_entries_live_15_minutes(store, clock):
    key = make_key("videos.list", {"myRating": "like"}, True)
    store.put(key, "videos.list", True, BODY)
    clock.advance(timedelta(minutes=14, seconds=59))
    assert store.get(key) == BODY
    clock.advance(timedelta(seconds=1))
    assert store.get(key) is None


@pytest.mark.req("CON-9")
def test_no_entry_lives_longer_than_30_days(store, clock):
    assert MAX_TTL == timedelta(days=30)
    key = make_key("videos.list", {"id": "LA000000001"}, False)
    store.put(key, "videos.list", False, BODY, ttl=timedelta(days=365))
    clock.advance(timedelta(days=30))
    assert store.get(key) is None
    assert store.count() == 0


@pytest.mark.req("CON-9")
def test_stored_expiry_is_capped(store):
    key = make_key("videos.list", {"id": "x"}, False)
    store.put(key, "videos.list", False, BODY, ttl=timedelta(days=90))
    created, expires = store.conn.execute("SELECT created_at, expires_at FROM cache").fetchone()
    assert datetime.fromisoformat(expires) - datetime.fromisoformat(created) == timedelta(days=30)


@pytest.mark.req("FR-7.7")
def test_key_never_contains_credentials():
    params = {"id": "LA000000001", "part": "snippet"}
    key = make_key("videos.list", params, False)
    assert key == make_key("videos.list", {**params, "key": "TEST-api-key"}, False)
    assert key == make_key("videos.list", {**params, "access_token": "TEST-token"}, False)
    assert "TEST" not in key and len(key) == 64  # a sha256 hex digest, nothing readable


@pytest.mark.req("FR-7.7")
def test_key_depends_on_method_params_and_scope():
    base = make_key("videos.list", {"id": "a", "part": "snippet"}, False)
    assert base == make_key("videos.list", {"part": "snippet", "id": "a"}, False)  # order-independent
    assert base != make_key("videos.list", {"id": "b", "part": "snippet"}, False)
    assert base != make_key("channels.list", {"id": "a", "part": "snippet"}, False)
    assert base != make_key("videos.list", {"id": "a", "part": "snippet"}, True)


@pytest.mark.req("FR-6.5", "NFR-SEC-6")
def test_purge_user_data_removes_only_user_rows(store):
    public = make_key("videos.list", {"id": "LA000000001"}, False)
    mine = make_key("playlists.list", {"mine": "true"}, True)
    liked = make_key("videos.list", {"myRating": "like"}, True)
    store.put(public, "videos.list", False, BODY)
    store.put(mine, "playlists.list", True, BODY)
    store.put(liked, "videos.list", True, BODY)
    assert store.purge_user_data() == 2
    assert store.get(public) == BODY
    assert store.get(mine) is None and store.get(liked) is None


@pytest.mark.req("NFR-SEC-6")
def test_clear_and_purge_expired(store, clock):
    store.put(make_key("search.list", {"q": "a"}, False), "search.list", False, BODY)
    store.put(make_key("videos.list", {"id": "a"}, False), "videos.list", False, BODY)
    clock.advance(timedelta(hours=7))  # search (6 h) expired, video (24 h) not
    assert store.purge_expired() == 1
    assert store.count() == 1
    assert store.clear() == 1
    assert store.count() == 0


@pytest.mark.req("FR-7.7")
def test_non_utc_clock_still_expires_correctly(tmp_path):
    ist = timezone(timedelta(hours=5, minutes=30))
    clock = FixedClock(T0.astimezone(ist))
    store = CacheStore(Settings(_env_file=None, mode="fixture", data_dir=tmp_path), clock)
    key = make_key("search.list", {"q": "a"}, False)
    store.put(key, "search.list", False, BODY)
    clock.advance(timedelta(hours=5))
    assert store.purge_expired() == 0 and store.get(key) == BODY
    clock.advance(timedelta(hours=1))
    assert store.purge_expired() == 1
    store.close()


@pytest.mark.req("CON-8")
def test_shares_the_ledger_sqlite_file(tmp_path, clock):
    from yvi_mcp.quota.ledger import Ledger

    settings = Settings(_env_file=None, mode="fixture", data_dir=tmp_path)
    ledger = Ledger(settings, clock=clock)
    store = CacheStore(settings, clock, conn=ledger.conn)
    tables = {r[0] for r in ledger.conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"cache", "ledger", "bucket_state"} <= tables
    assert [p.name for p in tmp_path.glob("*.sqlite3")] == ["yvi.sqlite3"]
    store.close()
