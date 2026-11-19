"""Weighted metadata and similarity calculations for CON-4 and FR-1.3."""

import math
from collections import Counter
from datetime import UTC, datetime

import pytest

from yvi_mcp.models import Channel, Chapter, Video
from yvi_mcp.services.text import (
    TfidfIndex,
    channel_document,
    cosine,
    load_stopwords,
    tokenize,
    top_terms,
    video_document,
)


@pytest.mark.req("CON-4")
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("ＭＡＴＲＩＸ and Subscribe to this VIDEO", ["matrix"]),
        (
            "review https://example.test/do-not-index 12:34 matrix 1:02:03 http://example.test core",
            ["review", "matrix", "core"],
        ),
        ("Matrices vectors class cats", ["matrices", "vector", "class", "cats"]),
        ("भारत का इतिहास और प्राचीन संस्कृति", ["भारत", "का", "इतिहास", "और", "प्राचीन", "संस्कृति"]),
        ("a 123 ७१२ x vector_space café", ["vector_space", "café"]),
        ("   … ⭐  ", []),
    ],
)
def test_tokenization(text, expected):
    assert tokenize(text) == expected


@pytest.mark.req("CON-4")
def test_stopwords_include_english_words_and_youtube_filler():
    assert {"and", "the", "subscribe", "playlist", "episode"} <= load_stopwords()


@pytest.mark.req("CON-4", "FR-1.3")
def test_tfidf_uses_document_frequency_raw_counts_and_l2_norm():
    index = TfidfIndex.fit([["matrix", "matrix", "rank"], ["matrix", "basis"], ["matrix"]])
    rare_idf = math.log(4 / 2) + 1
    assert index.idf == pytest.approx({"matrix": 1, "rank": rare_idf, "basis": rare_idf})

    vector = index.vector(["matrix", "matrix", "rank", "out_of_vocabulary"])
    norm = math.hypot(2, rare_idf)
    assert vector == pytest.approx({"matrix": 2 / norm, "rank": rare_idf / norm})
    assert math.hypot(*vector.values()) == pytest.approx(1.0)


@pytest.mark.req("CON-4", "FR-1.3")
def test_cosine_of_identical_disjoint_and_empty_vectors():
    index = TfidfIndex.fit([["matrix", "rank"], ["basis"]])
    matrix = index.vector(["matrix", "rank"])
    assert cosine(matrix, matrix) == pytest.approx(1.0)
    assert cosine(matrix, index.vector(["basis"])) == 0
    assert cosine(matrix, {}) == cosine({}, matrix) == 0
    assert index.vector([]) == index.vector(["unknown"]) == TfidfIndex.fit([]).vector(["matrix"]) == {}


@pytest.mark.req("CON-4")
def test_top_terms_sorts_ties_alphabetically_and_respects_k():
    vector = {"rank": 0.4, "matrix": 0.8, "basis": 0.4, "axis": 0.1}
    assert top_terms(vector, 3) == ["matrix", "basis", "rank"]
    assert top_terms(vector, 100) == ["matrix", "basis", "rank", "axis"]
    assert top_terms(vector, 0) == top_terms(vector, -1) == top_terms({}, 2) == []


def _video(**metadata):
    return Video(
        id="LA000000001",
        channel_id="UCLA00000000000000000001",
        channel_title="Linear algebra lab",
        published_at=datetime(2025, 1, 1, tzinfo=UTC),
        duration_s=600,
        category_id="27",
        **metadata,
    )


@pytest.mark.req("CON-4", "FR-1.3")
def test_video_document_weights_metadata_and_truncates_description():
    video = _video(title="Matrix", tags=["vectors pivot"], description="example".ljust(1000) + " omitted")
    chapters = (Chapter(start_s=0, title="Diagonalization"), Chapter(start_s=200, title="rank"))
    expected = {"matrix": 3, "vector": 2, "pivot": 2, "example": 1}
    assert Counter(video_document(video, chapters)) == {**expected, "diagonalization": 1, "rank": 1}
    assert Counter(video_document(video)) == expected


@pytest.mark.req("CON-4")
def test_channel_document_weights_metadata_and_recent_uploads():
    channel = Channel(
        id="UCLA00000000000000000001",
        title="Algebra",
        keywords=["matrix rank"],
        description="Linear systems",
    )
    upload = _video(title="Eigenvector", tags=["spectral theorem"], description="Excluded upload prose")
    expected = {"algebra": 3, "matrix": 2, "rank": 2, "linear": 1, "system": 1}
    assert Counter(channel_document(channel, [upload])) == {
        **expected,
        "eigenvector": 1,
        "spectral": 1,
        "theorem": 1,
    }
    assert Counter(channel_document(channel)) == expected
