"""Playlist analysis from a plan or from a YouTube playlist, over fixture mode (SK-1.3)."""

from datetime import UTC, datetime

import pytest

from yvi_mcp.errors import ErrorCode, YviError
from yvi_mcp.providers.base import FixedClock
from yvi_mcp.server.context import build_context
from yvi_mcp.services.playlist_analysis import analyse_playlist, parse_playlist_ref
from yvi_mcp.services.playlist_creator import create
from yvi_mcp.services.playlist_planner import plan_playlist

REQUEST = "1 hour of linear algebra in English, no video over 20 minutes"


@pytest.fixture
def fixture_ctx(settings_fixture):
    settings = settings_fixture.model_copy(update={"read_only": False})
    return build_context(settings, FixedClock(datetime(2026, 11, 25, 10, tzinfo=UTC)))


def _expected(videos):
    durations = [v.duration_s for v in videos]
    return {
        "count": len(videos),
        "total_duration_s": sum(durations),
        "distinct_channels": len({v.channel_id for v in videos}),
        "mean_duration_s": pytest.approx(sum(durations) / len(durations)),
        "max_duration_s": max(durations),
    }


def _summary(result):
    return {
        "count": result.count,
        "total_duration_s": result.total_duration_s,
        "distinct_channels": result.distinct_channels,
        "mean_duration_s": result.mean_duration_s,
        "max_duration_s": result.max_duration_s,
    }


@pytest.mark.req("SK-1.3")
def test_from_a_plan(fixture_ctx):
    plan = plan_playlist(fixture_ctx, REQUEST)
    result = analyse_playlist(fixture_ctx, plan_id=plan.plan_id)

    assert _summary(result) == _expected([item.video for item in plan.items])
    assert result.total_duration_s == plan.total_duration_s
    assert result.constraint_checks == plan.checks
    assert all(check.passed for check in result.constraint_checks)
    assert sum(result.category_mix.values()) == pytest.approx(100)
    assert all(not name.isdigit() for name in result.category_mix)  # names, not ids


@pytest.mark.req("SK-1.3")
def test_from_a_created_playlist_by_url_or_id(fixture_ctx):
    plan = plan_playlist(fixture_ctx, REQUEST)
    created = create(
        fixture_ctx, plan.plan_id, confirmation_token=plan.confirmation_token, elicitation_confirmed=False
    )
    by_url = analyse_playlist(fixture_ctx, playlist_ref=created.url)
    by_id = analyse_playlist(fixture_ctx, playlist_ref=created.playlist_id)

    assert by_url == by_id
    assert _summary(by_url) == _expected([item.video for item in plan.items])
    assert by_url.category_mix == analyse_playlist(fixture_ctx, plan_id=plan.plan_id).category_mix
    assert sum(by_url.category_mix.values()) == pytest.approx(100)
    assert by_url.constraint_checks is None
    assert by_url.warnings == []


@pytest.mark.req("SK-1.3")
def test_from_an_existing_fixture_playlist(fixture_ctx):
    playlist_id = "PLSYNTH000001"
    items = fixture_ctx.provider.playlist_items(playlist_id, 50)
    videos = fixture_ctx.provider.videos([item.video_id for item in items])
    result = analyse_playlist(
        fixture_ctx, playlist_ref=f"https://www.youtube.com/playlist?list={playlist_id}"
    )
    assert _summary(result) == _expected(videos)
    assert sum(result.category_mix.values()) == pytest.approx(100)


@pytest.mark.req("SK-1.3")
@pytest.mark.parametrize(
    ("plan_id", "playlist_ref"), [("abc", "PLSYNTH000001"), (None, None), ("", ""), ("", None)]
)
def test_exactly_one_input_is_required(fixture_ctx, plan_id, playlist_ref):
    with pytest.raises(YviError) as err:
        analyse_playlist(fixture_ctx, plan_id=plan_id, playlist_ref=playlist_ref)
    assert err.value.code is ErrorCode.INVALID_INPUT
    assert "plan_id or playlist_ref" in err.value.message


@pytest.mark.req("SK-1.3")
def test_unknown_plan_is_not_found(fixture_ctx):
    with pytest.raises(YviError) as err:
        analyse_playlist(fixture_ctx, plan_id="no-such-plan")
    assert err.value.code is ErrorCode.NOT_FOUND
    assert err.value.hint == "call plan_playlist again"


@pytest.mark.req("SK-1.3")
@pytest.mark.parametrize(
    ("ref", "expected"),
    [
        ("PLSYNTH000001", "PLSYNTH000001"),
        (" PLSYNTH000001 ", "PLSYNTH000001"),
        ("https://www.youtube.com/playlist?list=PLSYNTH000001", "PLSYNTH000001"),
        ("youtube.com/watch?v=LA000000001&list=PLSYNTH000002", "PLSYNTH000002"),
        ("https://m.youtube.com/playlist?list=PLFIX000001&index=2", "PLFIX000001"),
    ],
)
def test_parse_playlist_ref(ref, expected):
    assert parse_playlist_ref(ref) == expected


@pytest.mark.req("SK-1.3")
@pytest.mark.parametrize(
    "ref",
    [
        "",
        "short",
        "https://evil.example.com/playlist?list=PLSYNTH000001",
        "https://www.youtube.com/watch?v=LA000000001",
        "ftp://youtube.com/playlist?list=PLSYNTH000001",
        "https://www.youtube.com/playlist?list=bad id!",
        "x" * 501,
        "https://[bad-host/playlist?list=PLSYNTH000001",
    ],
)
def test_bad_playlist_ref_is_invalid_input(ref):
    with pytest.raises(YviError) as err:
        parse_playlist_ref(ref)
    assert err.value.code is ErrorCode.INVALID_INPUT


@pytest.mark.req("SK-1.3")
def test_unavailable_videos_and_the_50_cap_are_warned(fixture_ctx, monkeypatch):
    playlist_id = "PLSYNTH000001"
    items = fixture_ctx.provider.playlist_items(playlist_id, 50)
    padded = (items * 50)[:50]
    monkeypatch.setattr(fixture_ctx.provider, "playlist_items", lambda pid, n: padded)
    real_videos = fixture_ctx.provider.videos
    monkeypatch.setattr(fixture_ctx.provider, "videos", lambda ids: real_videos(ids)[1:])
    result = analyse_playlist(fixture_ctx, playlist_ref=playlist_id)
    dropped = sum(1 for item in padded if item.video_id == real_videos([items[0].video_id])[0].id)
    assert result.count == 50 - dropped
    assert f"{dropped} of 50 videos are private, deleted or unavailable and were skipped" in result.warnings
    assert "At most 50 videos are read; a longer playlist was cut there" in result.warnings


@pytest.mark.req("SK-1.3")
def test_empty_playlist(fixture_ctx, monkeypatch):
    monkeypatch.setattr(fixture_ctx.provider, "playlist_items", lambda pid, n: [])
    result = analyse_playlist(fixture_ctx, playlist_ref="PLSYNTH000001")
    assert (result.count, result.total_duration_s, result.category_mix) == (0, 0, {})
    assert result.mean_duration_s is None and result.max_duration_s is None
