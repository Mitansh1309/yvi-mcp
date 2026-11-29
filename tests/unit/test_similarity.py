"""Video similarity components, weighted scoring, and explanations."""

import math
from datetime import UTC, datetime

import pytest

from yvi_mcp.config import load_weights
from yvi_mcp.models import Video
from yvi_mcp.services.similarity import (
    duration_sim,
    language_match,
    reasons_for_video,
    score_video,
    shared_terms,
    topic_jaccard,
)

_VIDEO_WEIGHTS = {
    "text_cos": 0.55,
    "category_match": 0.15,
    "topic_jaccard": 0.15,
    "duration_sim": 0.10,
    "language_match": 0.05,
}


def _video(**overrides):
    fields = {
        "id": "LA000000001",
        "title": "Linear algebra",
        "channel_id": f"UCLA{1:020d}",
        "channel_title": "Linear Algebra Lab",
        "published_at": datetime(2025, 1, 1, tzinfo=UTC),
        "duration_s": 600,
        "category_id": "27",
        "default_language": "en",
        "topic_categories": ["algebra", "matrix"],
    }
    return Video(**(fields | overrides))


@pytest.mark.req("FR-1.3")
@pytest.mark.parametrize(
    ("a", "b", "score"),
    [(600, 600, 1.0), (60, 600, 0.0), (600, 30, 0.0), (None, 600, 0.0), (600, None, 0.0), (0, 60, 0.0)],
)
def test_duration_similarity_boundaries(a, b, score):
    assert duration_sim(a, b) == score


@pytest.mark.req("FR-1.3")
def test_duration_score_is_symmetric_and_uses_the_log_ratio():
    assert duration_sim(600, 300) == pytest.approx(1 - math.log(2) / math.log(10))
    assert duration_sim(300, 600) == pytest.approx(duration_sim(600, 300))


@pytest.mark.req("FR-1.3", "AS-4")
@pytest.mark.parametrize(
    ("a", "b", "score"),
    [("en", "en", 1.0), ("en", "hi", 0.0), (None, "en", 0.5), ("en", None, 0.5), (None, None, 0.5)],
)
def test_language_matches_and_missing_languages(a, b, score):
    assert language_match(a, b) == score


@pytest.mark.req("FR-1.3")
def test_topic_similarity_uses_distinct_categories_and_empty_is_zero():
    assert topic_jaccard([], []) == 0
    assert topic_jaccard(["algebra"], ["art"]) == 0
    assert topic_jaccard(["algebra", "algebra", "matrix"], ["matrix", "geometry"]) == pytest.approx(1 / 3)


@pytest.mark.req("FR-1.3")
def test_scoring_uses_weights_and_rounds_to_four_places():
    seed = _video()
    candidate = _video(duration_s=60, default_language=None, topic_categories=["algebra", "statistics"])
    weights = _VIDEO_WEIGHTS
    assert sum(load_weights()["video"].values()) == pytest.approx(1.0)

    component = 0.123456
    seed_vec = {"matrix": 1.0}
    cand_vec = {"matrix": component, "history": math.sqrt(1 - component**2)}
    score, contributions = score_video(seed_vec, cand_vec, seed, candidate, weights)
    assert contributions == pytest.approx(
        {
            "text_cos": 0.55 * component,
            "category_match": 0.15,
            "topic_jaccard": 0.05,
            "duration_sim": 0,
            "language_match": 0.025,
        }
    )
    assert score == 0.2929
    assert score_video(seed_vec, seed_vec, seed, seed, weights)[0] == 1.0


@pytest.mark.req("FR-1.3")
def test_weights_are_configurable_and_unknown_categories_do_not_match():
    video = _video(category_id=None)
    weights = dict.fromkeys(load_weights()["video"], 0.0) | {"category_match": 1.0}
    score, contributions = score_video({}, {}, video, video, weights)
    assert score == 0.0 and contributions["category_match"] == 0.0


@pytest.mark.req("FR-1.6", "FR-1.7")
def test_shared_terms_use_weight_product_and_alphabetic_tie_break():
    seed = {"zeta": 0.5, "gamma": 1.0, "alpha": 0.5, "beta": 0.25, "only_seed": 1.0}
    candidate = {"zeta": 0.2, "alpha": 0.2, "gamma": 0.05, "beta": 1.0, "only_candidate": 1.0}
    assert shared_terms(seed, candidate) == ["beta", "alpha", "zeta"]
    assert shared_terms(seed, candidate, 1) == ["beta"]
    assert shared_terms(seed, candidate, 0) == []


@pytest.mark.req("FR-1.6", "NFR-QUAL-8")
def test_reasons_explain_the_strongest_three_weighted_features():
    seed = _video()
    weights = _VIDEO_WEIGHTS
    vector = {"matrix": 1.0}
    _, contributions = score_video(vector, vector, seed, seed, weights)
    assert reasons_for_video(vector, vector, seed, seed, contributions, "Education") == [
        "shares terms: matrix",
        "same category: Education",
        "shared topic categories",
    ]


@pytest.mark.req("FR-1.6", "NFR-QUAL-8", "AS-4")
def test_reasons_cover_duration_language_missing_category_label_and_no_overlap():
    seed = _video(topic_categories=[])
    matches = _video(topic_categories=[])
    weights = _VIDEO_WEIGHTS
    _, contributions = score_video({}, {}, seed, matches, weights)
    assert reasons_for_video({}, {}, seed, matches, contributions) == [
        "same category",
        "similar length (10:00 vs 10:00)",
        "same language (en)",
    ]

    unknown = _video(category_id=None, duration_s=None, default_language=None, topic_categories=[])
    _, contributions = score_video({}, {}, seed, unknown, weights)
    assert reasons_for_video({}, {}, seed, unknown, contributions) == ["limited language metadata"]

    different = unknown.model_copy(update={"default_language": "hi"})
    _, contributions = score_video({}, {}, seed, different, weights)
    assert reasons_for_video({}, {}, seed, different, contributions) == ["no shared metadata signals"]
