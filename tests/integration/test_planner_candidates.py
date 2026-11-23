"""Planner candidate gathering and filters over fixture mode (FR-5.3, FR-5.4)."""

from datetime import UTC, datetime

import pytest

from yvi_mcp.parsing.constraints import InterpretedConstraints
from yvi_mcp.providers.base import FixedClock
from yvi_mcp.server.context import build_context
from yvi_mcp.services.playlist_planner import (
    Candidate,
    CandidatePool,
    apply_filters,
    duration_bucket,
    exclusion,
    gather_candidates,
    score_relevance,
    total_window,
)


@pytest.fixture
def fixture_ctx(settings_fixture):
    return build_context(settings_fixture, FixedClock(datetime(2026, 11, 20, 6, tzinfo=UTC)))


def constraints(topic, **extra):
    values = {"total_duration_minutes": 600, "max_video_minutes": 20, "language": "en", **extra}
    return InterpretedConstraints(topic=topic, **values)


@pytest.mark.req("FR-5.3", "FR-5.4")
def test_linear_algebra_english_max_20_minutes(fixture_ctx):
    c = constraints("linear algebra")
    pool = gather_candidates(fixture_ctx, c, seed=None)
    assert pool.search_calls == 5
    assert fixture_ctx.ledger.usage()["search"] == 5
    assert len({cand.video.id for cand in pool.candidates}) == len(pool.candidates)

    kept = apply_filters(pool, c)
    assert kept.candidates
    for cand in kept.candidates:
        assert 0 < cand.video.duration_s <= 20 * 60
        assert cand.video.language == "en"
    assert kept.excluded_counts["too_long"] > 0
    assert sum(kept.excluded_counts.values()) >= len(pool.candidates) - len(kept.candidates)


@pytest.mark.req("FR-5.4")
def test_edge_videos_are_counted_under_their_keys(fixture_ctx):
    c = constraints("synthetic", min_video_minutes=1)
    videos = fixture_ctx.provider.videos(
        ["LONGVID0001", "SHORTS00001", "LIVENOW0001", "UPCOMNG0001", "NOTAGS00001"]
    )
    pool = CandidatePool([_cand(v) for v in videos] + [_cand(videos[-1])], search_calls=0)
    kept = apply_filters(pool, c)
    assert [cand.video.id for cand in kept.candidates] == ["NOTAGS00001"]
    assert dict(kept.excluded_counts) == {
        "too_long": 1,
        "too_short": 1,
        "live_or_upcoming": 2,
        "duplicate": 1,
    }


@pytest.mark.req("FR-5.4")
def test_unknown_language_excluded_and_counted_unless_allowed(fixture_ctx):
    strict = constraints("machine learning")
    pool = gather_candidates(fixture_ctx, strict, seed=None)
    lenient = constraints("machine learning", allow_unknown_language=True)
    # Unknown-language videos that pass every other filter (a video counts under its first failing key).
    unknown = [
        cand.video.id
        for cand in pool.candidates
        if cand.video.language is None and exclusion(cand.video, lenient) is None
    ]
    assert unknown

    kept = apply_filters(pool, strict)
    assert kept.excluded_counts["unknown_language"] == len(unknown)
    assert not set(unknown) & {cand.video.id for cand in kept.candidates}

    allowed = apply_filters(pool, lenient)
    assert allowed.excluded_counts["unknown_language"] == 0
    assert set(unknown) <= {cand.video.id for cand in allowed.candidates}


@pytest.mark.req("FR-5.4")
def test_unknown_language_excluded_when_no_language_is_requested(fixture_ctx):
    video = fixture_ctx.provider.videos(["LA000000001"])[0].model_copy(
        update={"default_language": None, "default_audio_language": None}
    )
    c = constraints("x", language=None)
    assert exclusion(video, c) == "unknown_language"
    kept = apply_filters(CandidatePool([_cand(video)]), c)
    assert kept.candidates == []
    assert kept.excluded_counts["unknown_language"] == 1
    assert exclusion(video, constraints("x", language=None, allow_unknown_language=True)) is None


@pytest.mark.req("FR-5.3")
def test_relevance_favours_on_topic_videos_and_seed_is_skipped(fixture_ctx):
    c = constraints("linear algebra")
    seed = fixture_ctx.provider.videos(["LA000000001"])[0]
    pool = apply_filters(gather_candidates(fixture_ctx, c, seed=seed), c)
    assert "LA000000001" not in {cand.video.id for cand in pool.candidates}
    scored = score_relevance(fixture_ctx, pool, c, seed)
    assert all(0 <= cand.relevance <= 1 for cand in scored.candidates)
    best = max(scored.candidates, key=lambda cand: cand.relevance)
    assert best.video.id.startswith("LA")


@pytest.mark.req("FR-5.3")
def test_fewer_searches_when_the_target_is_small(fixture_ctx):
    c = InterpretedConstraints(topic="linear algebra", total_duration_minutes=10, max_video_minutes=20)
    pool = gather_candidates(fixture_ctx, c, seed=None)
    assert pool.search_calls == 3


def _cand(video):
    return Candidate(video, search_rank=1, result_count=1)


@pytest.mark.req("FR-5.3")
@pytest.mark.parametrize(
    ("minutes", "bucket"), [(None, "any"), (3, "short"), (4, "short"), (20, "medium"), (21, "any")]
)
def test_duration_bucket_for_q2(minutes, bucket):
    assert duration_bucket(minutes) == bucket


@pytest.mark.req("FR-5.4")
def test_not_public_no_duration_and_wrong_language_keys(fixture_ctx):
    c = constraints("x", language="hi")
    video = fixture_ctx.provider.videos(["LA000000001"])[0]
    assert exclusion(video.model_copy(update={"privacy_status": "unlisted"}), c) == "not_public"
    assert exclusion(video.model_copy(update={"duration_s": None}), c) == "no_duration"
    assert exclusion(video, c) == "wrong_language"
    assert exclusion(video, constraints("x", language=None)) is None


@pytest.mark.req("FR-5.3")
def test_query_with_no_results_skips_the_terms_search(fixture_ctx):
    pool = gather_candidates(fixture_ctx, constraints("zzqqxxnothing"), seed=None)
    assert pool.candidates == []
    assert pool.search_calls == 4  # q1, q2, then q4 and q5 because nothing usable was found; no q3


@pytest.mark.req("FR-5.3")
def test_relevance_without_seed(fixture_ctx):
    c = constraints("linear algebra")
    pool = score_relevance(fixture_ctx, apply_filters(gather_candidates(fixture_ctx, c, None), c), c, None)
    assert max(cand.relevance for cand in pool.candidates) > 0


@pytest.mark.req("FR-5.5")
def test_total_window_uses_tolerance():
    c = InterpretedConstraints(topic="x", total_duration_minutes=120, tolerance_percent=10)
    assert total_window(c) == (6480, 7200)
