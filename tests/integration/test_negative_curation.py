"""Negative and edge cases for playlist planning and analysis over fixture mode (TQ-4, FR-5.2)."""

from datetime import UTC, datetime, timedelta

import pytest

from yvi_mcp.errors import ErrorCode, YviError
from yvi_mcp.parsing.languages import LANGUAGE_NAMES
from yvi_mcp.providers.base import FixedClock
from yvi_mcp.server.context import build_context
from yvi_mcp.services.playlist_analysis import analyse_playlist
from yvi_mcp.services.playlist_planner import exclusion, gather_candidates, plan_playlist

NOW = datetime(2026, 11, 27, 10, tzinfo=UTC)
LA = "linear algebra"


@pytest.fixture
def clock():
    return FixedClock(NOW)


@pytest.fixture
def fixture_ctx(settings_fixture, clock):
    return build_context(settings_fixture, clock)


def _invalid(ctx, request=None, **structured):
    with pytest.raises(YviError) as err:
        plan_playlist(ctx, request, **structured)
    assert err.value.code is ErrorCode.INVALID_INPUT
    assert err.value.hint
    assert ctx.ledger.usage().get("search", 0) == 0  # refused before any search
    return err.value


@pytest.mark.req("TQ-4", "FR-5.2")
@pytest.mark.parametrize("request_text", [None, "", "2 hours"])
def test_no_topic_names_topic(fixture_ctx, request_text):
    err = _invalid(fixture_ctx, request_text, total_duration_minutes=60)
    assert "topic" in err.message


@pytest.mark.req("TQ-4", "FR-5.2")
@pytest.mark.anyio
@pytest.mark.parametrize("minutes", [4, 601])
async def test_total_duration_out_of_range_is_a_schema_error(mcp_client, minutes):
    result = await mcp_client.call_tool("plan_playlist", {"topic": LA, "total_duration_minutes": minutes})
    assert result.isError is True
    text = result.content[0].text
    assert "total_duration_minutes" in text
    assert "greater than or equal to 5" in text or "less than or equal to 600" in text


@pytest.mark.req("TQ-4", "FR-5.2")
def test_max_below_min_is_invalid(fixture_ctx):
    err = _invalid(
        fixture_ctx, topic=LA, total_duration_minutes=60, max_video_minutes=5, min_video_minutes=10
    )
    assert "max_video_minutes" in err.message and "min_video_minutes" in err.message

    err = _invalid(fixture_ctx, "1 hour of linear algebra, at least 10 minutes each, no video over 5 minutes")
    assert "max_video_minutes" in err.message


@pytest.mark.req("TQ-4", "FR-5.2")
def test_equal_max_and_min_is_allowed(fixture_ctx):
    with pytest.raises(YviError) as err:
        plan_playlist(
            fixture_ctx, topic=LA, total_duration_minutes=30, max_video_minutes=8, min_video_minutes=8
        )
    assert err.value.code is not ErrorCode.INVALID_INPUT  # validated; only the fixture data cannot fit it


@pytest.mark.req("TQ-4", "FR-5.2")
def test_unknown_language_lists_the_supported_names(fixture_ctx):
    err = _invalid(fixture_ctx, topic=LA, total_duration_minutes=60, language="Klingon")
    assert "language" in err.message and "Klingon" in err.message
    # Every supported language appears by name: one name per language code.
    named = {code for name, code in LANGUAGE_NAMES.items() if name.title() in err.hint}
    assert named == set(LANGUAGE_NAMES.values())


@pytest.mark.req("TQ-4", "FR-5.5")
def test_tolerance_50_works(fixture_ctx):
    result = plan_playlist(
        fixture_ctx, topic=LA, total_duration_minutes=60, language="en", tolerance_percent=50
    )
    assert 30 * 60 <= result.total_duration_s <= 60 * 60
    assert result.constraints.tolerance_percent == 50
    assert "0:30:00" in next(c.detail for c in result.checks if c.name == "total_duration")


@pytest.mark.req("TQ-4", "FR-5.5")
def test_max_videos_1(fixture_ctx):
    result = plan_playlist(
        fixture_ctx, topic=LA, total_duration_minutes=10, language="en", max_videos=1, tolerance_percent=50
    )
    assert len(result.items) == 1
    assert 5 * 60 <= result.total_duration_s <= 10 * 60
    assert result.estimated_creation_cost.units == 100


@pytest.mark.req("TQ-4", "FR-5.4")
def test_allow_unknown_language_includes_unknown_language_videos(fixture_ctx):
    from yvi_mcp.parsing.constraints import InterpretedConstraints

    lenient = InterpretedConstraints(
        topic="machine learning", total_duration_minutes=600, language="en", allow_unknown_language=True
    )
    pool = gather_candidates(fixture_ctx, lenient, seed=None)
    unknown = {
        c.video.id
        for c in pool.candidates
        if c.video.language is None and exclusion(c.video, lenient) is None
    }
    assert unknown

    strict = plan_playlist(fixture_ctx, topic="machine learning", total_duration_minutes=120, language="en")
    allowed = plan_playlist(
        fixture_ctx,
        topic="machine learning",
        total_duration_minutes=120,
        language="en",
        allow_unknown_language=True,
    )
    assert not unknown & {item.video.id for item in strict.items}
    assert strict.excluded_counts.get("unknown_language", 0) > 0
    assert allowed.excluded_counts.get("unknown_language", 0) == 0
    assert unknown & {item.video.id for item in allowed.items}
    assert next(c for c in allowed.checks if c.name == "language").passed


@pytest.mark.req("TQ-4", "FR-5.7")
def test_expired_plan_for_analyse_playlist(fixture_ctx, clock):
    plan = plan_playlist(fixture_ctx, topic=LA, total_duration_minutes=30, language="en")
    assert analyse_playlist(fixture_ctx, plan_id=plan.plan_id).count == len(plan.items)
    clock.advance(timedelta(minutes=16))
    with pytest.raises(YviError) as err:
        analyse_playlist(fixture_ctx, plan_id=plan.plan_id)
    assert err.value.code is ErrorCode.CONFIRMATION_REQUIRED
    assert err.value.hint == "call plan_playlist again"
