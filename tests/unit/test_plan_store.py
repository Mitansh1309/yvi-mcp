"""Plan store: expiry, single-use tokens, hash binding, cancel (FR-5.7)."""

from datetime import UTC, datetime, timedelta

import pytest

from yvi_mcp.errors import ErrorCode, YviError
from yvi_mcp.models import Video
from yvi_mcp.parsing.constraints import InterpretedConstraints
from yvi_mcp.providers.base import FixedClock
from yvi_mcp.server.schemas import PlanItem, VideoView
from yvi_mcp.services.plan_store import Plan, PlanStore, plan_hash

START = datetime(2026, 11, 23, 10, tzinfo=UTC)


def _item(position: int, video_id: str) -> PlanItem:
    video = Video(
        id=video_id,
        title=f"Video {video_id}",
        channel_id="UC" + "A" * 22,
        channel_title="Channel",
        published_at=START,
        duration_s=600,
        category_id="27",
    )
    return PlanItem(position=position, video=VideoView.from_video(video), relevance=0.5)


def _plan(*ids: str, title: str | None = None) -> Plan:
    constraints = InterpretedConstraints(topic="linear algebra", total_duration_minutes=30, title=title)
    return Plan(constraints=constraints, items=[_item(i + 1, vid) for i, vid in enumerate(ids)])


@pytest.fixture
def clock():
    return FixedClock(START)


@pytest.fixture
def store(settings_fixture, clock):
    return PlanStore(settings_fixture, clock)


def _refused(store, plan_id, token, message):
    with pytest.raises(YviError) as err:
        store.validate(plan_id, token)
    assert err.value.code is ErrorCode.CONFIRMATION_REQUIRED
    assert message in err.value.message
    assert err.value.hint == "call plan_playlist again"


@pytest.mark.req("FR-5.7")
def test_create_assigns_id_token_hash_and_expiry(store):
    plan = _plan("AAAAAAAAAA1", "AAAAAAAAAA2")
    plan_id, token = store.create(plan)
    assert len(plan_id) == 32 and int(plan_id, 16) >= 0
    assert len(token) >= 32
    assert plan.state == "planned"
    assert plan.hash == plan_hash(["AAAAAAAAAA1", "AAAAAAAAAA2"], None, "private")
    assert plan.expires_at == START + timedelta(minutes=15)
    assert store.validate(plan_id, token) is plan
    assert store.get(plan_id) is plan
    assert store.get("missing") is None


@pytest.mark.req("FR-5.7")
def test_plan_expires_after_the_ttl(store, clock):
    plan_id, token = store.create(_plan("AAAAAAAAAA1"))
    clock.advance(timedelta(minutes=14, seconds=59))
    assert store.validate(plan_id, token).state == "planned"
    clock.advance(timedelta(minutes=1, seconds=1))  # 16 minutes in
    _refused(store, plan_id, token, "expired")
    assert store.get(plan_id).state == "expired"


@pytest.mark.req("FR-5.7")
def test_ttl_comes_from_settings(settings_fixture, clock):
    store = PlanStore(settings_fixture.model_copy(update={"plan_ttl_minutes": 2}), clock)
    plan_id, token = store.create(_plan("AAAAAAAAAA1"))
    clock.advance(timedelta(minutes=3))
    _refused(store, plan_id, token, "expired")


@pytest.mark.req("FR-5.7")
def test_token_is_single_use(store):
    plan_id, token = store.create(_plan("AAAAAAAAAA1"))
    store.validate(plan_id, token)
    store.mark_used(plan_id)
    _refused(store, plan_id, token, "already been used")


@pytest.mark.req("FR-5.7")
def test_wrong_or_missing_token_is_rejected(store):
    plan_id, _ = store.create(_plan("AAAAAAAAAA1"))
    other_id, other_token = store.create(_plan("AAAAAAAAAA2"))
    _refused(store, plan_id, "not-the-token", "does not match")
    _refused(store, plan_id, other_token, "does not match")
    _refused(store, plan_id, None, "does not match")
    _refused(store, "no-such-plan", other_token, "not found")
    assert store.validate(other_id, other_token).id == other_id


@pytest.mark.req("FR-5.7")
@pytest.mark.parametrize("bad", ["é", "tökén", "令牌", "\u0000", "a" * 32 + "é"])
def test_non_ascii_token_is_rejected_and_the_valid_token_still_works(store, bad):
    plan_id, token = store.create(_plan("AAAAAAAAAA1"))
    _refused(store, plan_id, bad, "does not match")
    assert store.validate(plan_id, token).id == plan_id


@pytest.mark.req("FR-5.7")
def test_hash_changes_if_items_change_and_the_token_stops_working(store):
    plan = _plan("AAAAAAAAAA1", "AAAAAAAAAA2")
    plan_id, token = store.create(plan)
    original = plan.hash
    assert plan_hash(["AAAAAAAAAA2", "AAAAAAAAAA1"], None) != original
    assert plan_hash(["AAAAAAAAAA1", "AAAAAAAAAA2"], "Other title") != original
    assert plan_hash(["AAAAAAAAAA1", "AAAAAAAAAA2"], None, "public") != original
    plan.items.append(_item(3, "AAAAAAAAAA3"))
    _refused(store, plan_id, token, "plan changed")


@pytest.mark.req("FR-5.7")
def test_cancel(store):
    plan_id, token = store.create(_plan("AAAAAAAAAA1"))
    store.cancel(plan_id)
    assert store.get(plan_id).state == "cancelled"
    _refused(store, plan_id, token, "cancelled")


@pytest.mark.req("FR-5.7")
def test_states_and_results(store):
    plan_id, token = store.create(_plan("AAAAAAAAAA1"))
    store.set_state(plan_id, "creating")
    _refused(store, plan_id, token, "plan is creating")
    with pytest.raises(ValueError, match="unknown plan state"):
        store.set_state(plan_id, "done")
    with pytest.raises(YviError, match="plan not found"):
        store.set_state("no-such-plan", "created")
    with pytest.raises(YviError, match="plan not found"):
        store.mark_used("no-such-plan")

    assert store.result_for(token) is None
    assert store.result_for(None) is None
    store.store_result(token, {"playlist_id": "PL123"})
    assert store.result_for(token) == {"playlist_id": "PL123"}
    assert store.get(plan_id).result == {"playlist_id": "PL123"}


@pytest.mark.req("FR-5.7")
def test_confirmed_plan_still_validates(store):
    plan_id, token = store.create(_plan("AAAAAAAAAA1"))
    store.set_state(plan_id, "confirmed")
    assert store.validate(plan_id, token).state == "confirmed"


@pytest.mark.req("FR-5.12")
def test_exclusive_lets_one_caller_in_at_a_time(store):
    plan_id, _ = store.create(_plan("AAAAAAAAAA1", "AAAAAAAAAA2"))
    with store.exclusive(plan_id):
        with pytest.raises(YviError) as err, store.exclusive(plan_id):
            pass
        assert err.value.code is ErrorCode.CONFIRMATION_REQUIRED
        assert "already being created" in err.value.message
        assert "same confirmation_token" in err.value.hint
    with pytest.raises(RuntimeError), store.exclusive(plan_id):  # released even when the body fails
        raise RuntimeError("boom")
    with store.exclusive(plan_id):
        pass
