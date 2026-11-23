"""plan_playlist over fixture mode: preview, checks, cost, tokens and infeasible plans (FR-5.1–5.7)."""

import re
from datetime import UTC, datetime, timedelta

import pytest

from yvi_mcp.errors import ErrorCode, YviError
from yvi_mcp.parsing.constraints import InterpretedConstraints
from yvi_mcp.providers.base import FixedClock
from yvi_mcp.server.context import build_context
from yvi_mcp.server.schemas import PlanItem
from yvi_mcp.services.lookup import to_video_view
from yvi_mcp.services.playlist_planner import build_checks, creation_cost, plan_playlist

NOW = datetime(2026, 11, 23, 10, tzinfo=UTC)
REQUEST = "Build a 2 hour playlist on linear algebra, no video over 20 minutes, in English"
MESSAGE = re.compile(r"^Best achievable total is \d+:\d\d:\d\d with \d+ videos; binding constraint: (.+)$")


@pytest.fixture
def fixture_ctx(settings_fixture):
    return build_context(settings_fixture, FixedClock(NOW))


def _languages(ctx, items):
    videos = ctx.provider.videos([item.video.id for item in items])
    return {video.language for video in videos}


def _unsatisfiable(ctx, request, **structured):
    stored = len(ctx.plan_store._plans)
    with pytest.raises(YviError) as err:
        plan_playlist(ctx, request, **structured)
    assert err.value.code is ErrorCode.CONSTRAINTS_UNSATISFIABLE
    assert err.value.hint
    match = MESSAGE.match(err.value.message)
    assert match, err.value.message
    assert len(ctx.plan_store._plans) == stored  # nothing is stored for an infeasible plan
    return err.value, match.group(1)


@pytest.mark.req("FR-5.1", "FR-5.2", "FR-5.3", "FR-5.4", "FR-5.5", "FR-5.7", "IR-3")
def test_two_hours_of_linear_algebra_in_english(fixture_ctx):
    result = plan_playlist(fixture_ctx, REQUEST)

    assert 108 * 60 <= result.total_duration_s <= 120 * 60
    assert result.total_duration_s == sum(item.video.duration_s for item in result.items)
    assert all(item.video.duration_s <= 20 * 60 for item in result.items)
    assert _languages(fixture_ctx, result.items) == {"en"}
    assert [check.name for check in result.checks] == [
        "total_duration",
        "max_video_minutes",
        "min_video_minutes",
        "language",
        "max_videos",
        "no_duplicates",
    ]
    assert all(check.passed for check in result.checks)
    n = len(result.items)
    assert result.estimated_creation_cost.units == 50 + 50 * n
    assert result.instructions == (
        f"Reply yes to create this playlist (private by default). Estimated cost: {50 + 50 * n} units."
    )
    assert fixture_ctx.ledger.usage()["search"] == 5

    assert [item.position for item in result.items] == list(range(1, n + 1))
    relevance = [item.relevance for item in result.items]
    assert relevance == sorted(relevance, reverse=True)
    assert len({item.video.id for item in result.items}) == n

    c = result.constraints
    assert (c.topic, c.total_duration_minutes, c.max_video_minutes, c.language) == (
        "linear algebra",
        120,
        20,
        "en",
    )
    assert c.sources["topic"] == "parsed" and c.sources["tolerance_percent"] == "default"
    assert result.excluded_counts["too_long"] > 0

    plan = fixture_ctx.plan_store.validate(result.plan_id, result.confirmation_token)
    assert plan.items == result.items
    assert result.expires_at == NOW + timedelta(minutes=15)


@pytest.mark.req("FR-5.1", "FR-5.2")
def test_structured_input_overrides_parsed_input(fixture_ctx):
    result = plan_playlist(
        fixture_ctx,
        "2 hours of python, no video over 20 minutes",
        topic="linear algebra",
        language="English",
        total_duration_minutes=60,
    )
    c = result.constraints
    assert (c.topic, c.total_duration_minutes, c.language, c.max_video_minutes) == (
        "linear algebra",
        60,
        "en",
        20,
    )
    assert c.sources["topic"] == c.sources["total_duration_minutes"] == c.sources["language"] == "structured"
    assert c.sources["max_video_minutes"] == "parsed"
    assert 54 * 60 <= result.total_duration_s <= 60 * 60
    assert all(item.video.id.startswith("LA") for item in result.items)


@pytest.mark.req("FR-5.2")
def test_missing_duration_names_the_field(fixture_ctx):
    with pytest.raises(YviError) as err:
        plan_playlist(fixture_ctx, "linear algebra videos in English")
    assert err.value.code is ErrorCode.INVALID_INPUT
    assert "total_duration_minutes" in err.value.message
    assert fixture_ctx.ledger.usage().get("search", 0) == 0


@pytest.mark.req("FR-5.6")
def test_guitar_chords_in_hindi_is_bound_by_language(fixture_ctx):
    err, binding = _unsatisfiable(fixture_ctx, "3 hours of guitar chords in Hindi")
    assert binding == "language"
    assert err.details["binding_constraint"] == "language"
    assert 0 < err.details["best_total_s"] < 3 * 3600
    assert err.details["excluded_counts"]["wrong_language"] > 0
    assert fixture_ctx.ledger.usage()["search"] <= 5


@pytest.mark.req("FR-5.6")
def test_item_limit_too_small_is_bound_by_max_length(fixture_ctx):
    err, binding = _unsatisfiable(fixture_ctx, REQUEST, max_videos=3)
    assert binding == "max_video_minutes"
    assert err.details["best_count"] <= 3


@pytest.mark.req("FR-5.5", "FR-5.6")
def test_zero_tolerance_needs_an_exact_total(fixture_ctx):
    result = plan_playlist(fixture_ctx, "90 minutes of python", tolerance_percent=0)
    assert result.total_duration_s == 90 * 60
    assert all(check.passed for check in result.checks)

    _, binding = _unsatisfiable(fixture_ctx, "30 minutes of linear algebra in English", tolerance_percent=0)
    assert binding == "not enough matching videos"


@pytest.mark.req("FR-5.5")
def test_max_videos_respected(fixture_ctx):
    result = plan_playlist(fixture_ctx, "1 hour of linear algebra in English", max_videos=3)
    assert 0 < len(result.items) <= 3
    assert next(check for check in result.checks if check.name == "max_videos").passed
    assert result.estimated_creation_cost.units == 50 + 50 * len(result.items)


@pytest.mark.req("FR-5.1")
def test_seed_video_is_used_and_left_out(fixture_ctx):
    result = plan_playlist(fixture_ctx, "1 hour of linear algebra in English", seed_video_id="LA000000001")
    assert "LA000000001" not in {item.video.id for item in result.items}

    with pytest.raises(YviError) as err:
        plan_playlist(fixture_ctx, "1 hour of linear algebra", seed_video_id="ZZZZZZZZZZZ")
    assert err.value.code is ErrorCode.NOT_FOUND
    assert "seed_video_id" in err.value.message


@pytest.mark.req("FR-5.2")
def test_phrases_not_understood_are_warned(fixture_ctx):
    result = plan_playlist(fixture_ctx, "1 hour of linear algebra, 30 minutes")
    assert result.warnings == ["Not understood: 30 minutes"]
    assert result.constraints.total_duration_minutes == 60


@pytest.mark.req("FR-5.6")
def test_shortage_when_nothing_can_be_relaxed(fixture_ctx):
    _, binding = _unsatisfiable(
        fixture_ctx, "10 hours of guitar chords", allow_unknown_language=True, max_videos=3
    )
    assert binding == "not enough matching videos"


@pytest.mark.req("FR-5.5")
def test_checks_report_failures(fixture_ctx):
    videos = fixture_ctx.provider.videos(["LONGVID0001", "SHORTS00001", "NOTAGS00001"])
    videos.append(videos[-1])  # a duplicate
    items = [
        PlanItem(position=i, video=to_video_view(fixture_ctx, v), relevance=0.5) for i, v in enumerate(videos)
    ]
    c = InterpretedConstraints(
        topic="x",
        total_duration_minutes=10,
        max_video_minutes=20,
        min_video_minutes=1,
        language="hi",
        max_videos=2,
    )
    checks = {check.name: check for check in build_checks(c, items)}
    assert not any(check.passed for check in checks.values())
    assert "wanted hi" in checks["language"].detail

    lenient = c.model_copy(update={"language": "en", "allow_unknown_language": True})
    assert {check.name: check.passed for check in build_checks(lenient, items[2:3])}["language"]


@pytest.mark.req("FR-5.7")
def test_creation_cost_is_50_plus_50_per_video():
    assert creation_cost(0).units == 50
    assert creation_cost(14).units == 750
