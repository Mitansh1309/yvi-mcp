"""Playlist creation over fixture mode with writes allowed (FR-5.8, FR-5.10–5.13, NFR-SAFE-1, NFR-SAFE-3)."""

from datetime import UTC, datetime

import pytest

from yvi_mcp.errors import ErrorCode, YviError
from yvi_mcp.providers.base import FixedClock
from yvi_mcp.runtime import CallInfo, current_call
from yvi_mcp.server.context import build_context
from yvi_mcp.services.playlist_creator import create
from yvi_mcp.services.playlist_planner import plan_playlist

NOW = datetime(2026, 11, 24, 10, tzinfo=UTC)
REQUEST = "1 hour of linear algebra in English"


@pytest.fixture
def make_ctx(settings_fixture, monkeypatch):
    def make(fail: str | None = None, **updates):
        if fail:
            monkeypatch.setenv("YVI_FAIL", fail)
        else:
            monkeypatch.delenv("YVI_FAIL", raising=False)
        settings = settings_fixture.model_copy(update={"read_only": False, **updates})
        return build_context(settings, FixedClock(NOW))

    return make


def _plan(ctx, **structured):
    return plan_playlist(ctx, REQUEST, **structured)


def _playlist_ids(ctx):
    return [playlist.id for playlist in ctx.provider.my_playlists(50)]


def _video_ids(ctx, playlist_id):
    """The playlist's videos in order, read past the cache."""
    token = current_call.set(CallInfo(tool_name="test", fresh=True))
    try:
        return [item.video_id for item in ctx.provider.playlist_items(playlist_id, 100)]
    finally:
        current_call.reset(token)


def _count_inserts(ctx, monkeypatch, fail_after: int | None = None):
    """Wrap ``insert_playlist_item`` to count calls, optionally crashing after ``fail_after`` calls."""
    calls = []
    original = ctx.provider.insert_playlist_item

    def wrapped(playlist_id, video_id, position):
        if fail_after is not None and len(calls) >= fail_after:
            raise RuntimeError("simulated crash")
        calls.append(video_id)
        return original(playlist_id, video_id, position)

    monkeypatch.setattr(ctx.provider, "insert_playlist_item", wrapped)
    return calls


def _refused(ctx, plan, code, **kwargs):
    before = _playlist_ids(ctx)
    with pytest.raises(YviError) as err:
        create(ctx, plan.plan_id, **{"confirmation_token": plan.confirmation_token, **kwargs})
    assert err.value.code is code
    assert err.value.hint
    assert _playlist_ids(ctx) == before  # nothing was written
    return err.value


@pytest.mark.req("FR-5.8", "FR-5.11", "NFR-SAFE-1", "NFR-SAFE-3")
def test_success_private_ordered_and_described(make_ctx):
    ctx = make_ctx()
    plan = _plan(ctx)
    result = create(
        ctx, plan.plan_id, confirmation_token=plan.confirmation_token, elicitation_confirmed=False
    )

    ids = [item.video.id for item in plan.items]
    assert result.status == "created"
    assert result.privacy_status == "private"
    assert result.inserted == len(ids) and result.failed == []
    assert result.idempotent_replay is False
    assert result.url == f"https://www.youtube.com/playlist?list={result.playlist_id}"
    assert result.title == "Linear algebra – 1h00m (YVI)"
    assert _video_ids(ctx, result.playlist_id) == ids

    playlist = next(p for p in ctx.provider.my_playlists(50) if p.id == result.playlist_id)
    assert playlist.privacy_status == "private"
    assert playlist.description.startswith(
        "Created by YVI-MCP on 2026-11-24. Constraints: topic linear algebra"
    )
    assert "language en" in playlist.description
    assert playlist.description.endswith("Selected from YouTube metadata.")
    assert ctx.plan_store.get(plan.plan_id).state == "created"


@pytest.mark.req("FR-5.11")
def test_title_and_privacy_can_be_chosen(make_ctx):
    ctx = make_ctx()
    plan = _plan(ctx, max_video_minutes=20, min_video_minutes=1)
    result = create(
        ctx,
        plan.plan_id,
        confirmation_token=plan.confirmation_token,
        elicitation_confirmed=False,
        privacy_status="unlisted",
        title="My algebra list",
    )
    playlist = next(p for p in ctx.provider.my_playlists(50) if p.id == result.playlist_id)
    assert (playlist.title, playlist.privacy_status) == ("My algebra list", "unlisted")
    assert "max 20 min per video, min 1 min per video" in playlist.description


@pytest.mark.req("FR-5.8", "NFR-SAFE-1")
def test_no_token_or_wrong_token_is_refused(make_ctx):
    ctx = make_ctx()
    plan = _plan(ctx)
    for token in (None, "", "wrong-token", "é"):
        err = _refused(
            ctx, plan, ErrorCode.CONFIRMATION_REQUIRED, confirmation_token=token, elicitation_confirmed=False
        )
        assert err.hint == "call plan_playlist again"
    _refused(ctx, plan, ErrorCode.CONFIRMATION_REQUIRED, confirmation_token=None, elicitation_confirmed=False)
    with pytest.raises(YviError) as err:
        create(ctx, "no-such-plan", confirmation_token=None, elicitation_confirmed=True)
    assert err.value.code is ErrorCode.CONFIRMATION_REQUIRED
    assert ctx.plan_store.validate(plan.plan_id, plan.confirmation_token)  # still usable


@pytest.mark.req("FR-5.8")
def test_elicitation_confirmation_needs_no_token(make_ctx):
    ctx = make_ctx()
    plan = _plan(ctx)
    result = create(ctx, plan.plan_id, confirmation_token=None, elicitation_confirmed=True)
    assert result.status == "created"
    again = create(ctx, plan.plan_id, confirmation_token=plan.confirmation_token, elicitation_confirmed=False)
    assert again.idempotent_replay is True


@pytest.mark.req("FR-5.10")
def test_budget_too_small_writes_nothing_and_keeps_the_token(make_ctx, monkeypatch):
    ctx = make_ctx(budget_units=100)
    plan = _plan(ctx, max_videos=5)
    assert len(plan.items) == 5
    calls = _count_inserts(ctx, monkeypatch)
    err = _refused(ctx, plan, ErrorCode.QUOTA_BUDGET_INSUFFICIENT, elicitation_confirmed=False)
    assert err.details["estimate"]["units"] == 300
    assert calls == []
    assert ctx.plan_store.validate(plan.plan_id, plan.confirmation_token).state == "planned"


@pytest.mark.req("NFR-SAFE-1")
def test_read_only_sign_in_is_refused_before_writing(make_ctx):
    ctx = make_ctx(fixture_auth="readonly")
    plan = _plan(ctx)
    _refused(ctx, plan, ErrorCode.INSUFFICIENT_SCOPE, elicitation_confirmed=False)
    assert ctx.plan_store.validate(plan.plan_id, plan.confirmation_token).state == "planned"


@pytest.mark.req("NFR-SAFE-1")
def test_read_only_mode_fails_the_plan(make_ctx):
    ctx = make_ctx(read_only=True)
    plan = _plan(ctx)
    _refused(ctx, plan, ErrorCode.INSUFFICIENT_SCOPE, elicitation_confirmed=False)
    assert ctx.plan_store.get(plan.plan_id).state == "failed"
