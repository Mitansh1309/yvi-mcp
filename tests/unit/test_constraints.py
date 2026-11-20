"""Playlist request parsing and constraint merging (FR-5.1, FR-5.2)."""

import pytest

from yvi_mcp.errors import ErrorCode, YviError
from yvi_mcp.parsing.constraints import (
    InterpretedConstraints,
    ParsedConstraints,
    duration_to_minutes,
    merge_constraints,
    parse_playlist_request,
)
from yvi_mcp.parsing.languages import normalize_language

# (request, topic, total, max per video, min per video, language, max videos)
PHRASINGS = [
    # totals
    ("2 hours of linear algebra", "linear algebra", 120, None, None, None, None),
    ("python basics 2 hrs", "python basics", 120, None, None, None, None),
    ("1.5h of machine learning", "machine learning", 90, None, None, None, None),
    ("Make me a playlist on react hooks, 90 min", "react hooks", 90, None, None, None, None),
    ("1h30 guitar chords", "guitar chords", 90, None, None, None, None),
    ("1 hour 30 minutes of pasta cooking", "pasta cooking", 90, None, None, None, None),
    ("two hours of indian history", "indian history", 120, None, None, None, None),
    ("half an hour about python decorators", "python decorators", 30, None, None, None, None),
    ("twelve hours of lectures", "lectures", 720, None, None, None, None),
    ("an hour of jazz theory", "jazz theory", 60, None, None, None, None),
    # maximum per video
    ("1 hour of chess, no video over 20 minutes", "chess", 60, 20, None, None, None),
    ("2 hours of physics no video longer than 15 min", "physics", 120, 15, None, None, None),
    ("build me a playlist about calculus, each under 15 min, 1 hour", "calculus", 60, 15, None, None, None),
    ("max 20 min per video, 1 hour of linear algebra", "linear algebra", 60, 20, None, None, None),
    (
        "videos shorter than 10 minutes, 45 minutes of guitar chords",
        "guitar chords",
        45,
        10,
        None,
        None,
        None,
    ),
    # minimum per video
    ("at least 5 minutes each, 2 hours of python", "python", 120, None, 5, None, None),
    ("no shorts, an hour of cooking", "cooking", 60, None, 1, None, None),
    # language
    ("3 hours of history in Hindi", "history", 180, None, None, "hi", None),
    ("Hindi videos on cricket for 1 hour", "cricket", 60, None, None, "hi", None),
    ("3 hours of history, language: ta", "history", 180, None, None, "ta", None),
    ("English language podcasts on finance 1 hour", "podcasts on finance", 60, None, None, "en", None),
    (
        "please create a playlist for data structures 2 hours in Tamil",
        "data structures",
        120,
        None,
        None,
        "ta",
        None,
    ),
    # count
    ("10 videos about rust, 2 hours", "rust", 120, None, None, None, 10),
    ("at most 8 videos of machine learning, 1 hour", "machine learning", 60, None, None, None, 8),
    ("five videos on yoga, 30 min", "yoga", 30, None, None, None, 5),
    # mixed order and case
    (
        "2 hours of linear algebra in Hindi no video over 20 minutes",
        "linear algebra",
        120,
        20,
        None,
        "hi",
        None,
    ),
    (
        "2 HOURS OF LINEAR ALGEBRA IN HINDI NO VIDEO OVER 20 MINUTES",
        "LINEAR ALGEBRA",
        120,
        20,
        None,
        "hi",
        None,
    ),
    ("no video over 10 min, in Spanish, 90 min of salsa, at most 12 videos", "salsa", 90, 10, None, "es", 12),
    ("Japanese videos, 1h of origami, at least 3 minutes each", "origami", 60, None, 3, "ja", None),
    ("Please make a playlist: German grammar, 45 min, no shorts", "German grammar", 45, None, 1, None, None),
]


@pytest.mark.req("FR-5.1")
@pytest.mark.parametrize(("text", "topic", "total", "max_v", "min_v", "language", "count"), PHRASINGS)
def test_phrasings(text, topic, total, max_v, min_v, language, count):
    parsed = parse_playlist_request(text)
    assert parsed.topic == topic
    assert parsed.total_duration_minutes == total
    assert parsed.max_video_minutes == max_v
    assert parsed.min_video_minutes == min_v
    assert parsed.language == language
    assert parsed.max_videos == count


@pytest.mark.req("FR-5.1")
def test_phrasing_table_has_30_cases():
    assert len(PHRASINGS) == 30


@pytest.mark.req("FR-5.1")
def test_unrecognised_constraints_go_to_unparsed():
    parsed = parse_playlist_request("1 hour of python and 30 minutes extra, language: xx")
    assert parsed.total_duration_minutes == 60
    assert parsed.unparsed == ["language: xx", "30 minutes"]


@pytest.mark.req("FR-5.1")
def test_topic_extraction_keeps_inner_words():
    assert (
        parse_playlist_request("machine learning for beginners, 1 hour").topic
        == "machine learning for beginners"
    )


@pytest.mark.req("FR-5.1")
def test_empty_request_parses_to_nothing():
    assert parse_playlist_request("") == ParsedConstraints()


@pytest.mark.req("FR-5.2")
def test_structured_overrides_parsed_and_defaults_fill_the_rest():
    parsed = parse_playlist_request("2 hours of linear algebra in Hindi no video over 20 minutes")
    merged = merge_constraints(parsed, {"total_duration_minutes": 90, "language": "Tamil", "title": "LA"})
    assert merged == InterpretedConstraints(
        topic="linear algebra",
        total_duration_minutes=90,
        max_video_minutes=20,
        language="ta",
        title="LA",
        sources={
            "topic": "parsed",
            "total_duration_minutes": "structured",
            "max_video_minutes": "parsed",
            "min_video_minutes": "default",
            "language": "structured",
            "max_videos": "default",
            "tolerance_percent": "default",
            "allow_unknown_language": "default",
            "title": "structured",
        },
    )


@pytest.mark.req("FR-5.2")
def test_structured_only_without_request_text():
    merged = merge_constraints(
        ParsedConstraints(), {"topic": "chess", "total_duration_minutes": 30, "max_videos": 5}
    )
    assert (merged.topic, merged.total_duration_minutes, merged.max_videos) == ("chess", 30, 5)
    assert merged.sources["topic"] == "structured"


@pytest.mark.req("FR-5.2")
def test_missing_duration_is_invalid_input_naming_the_field():
    with pytest.raises(YviError) as raised:
        merge_constraints(parse_playlist_request("a playlist about linear algebra"), {})
    assert raised.value.code is ErrorCode.INVALID_INPUT
    assert "total_duration_minutes" in str(raised.value)
    assert raised.value.hint


@pytest.mark.req("FR-5.2")
def test_missing_topic_is_invalid_input_naming_the_field():
    with pytest.raises(YviError) as raised:
        merge_constraints(parse_playlist_request("2 hours"), {})
    assert raised.value.code is ErrorCode.INVALID_INPUT
    assert "topic" in str(raised.value)
    assert raised.value.hint


@pytest.mark.req("FR-5.2")
def test_unknown_structured_language_is_invalid_input():
    with pytest.raises(YviError) as raised:
        merge_constraints(
            ParsedConstraints(), {"topic": "x", "total_duration_minutes": 10, "language": "Klingon"}
        )
    assert raised.value.code is ErrorCode.INVALID_INPUT
    assert "language" in str(raised.value)


@pytest.mark.req("FR-5.2")
def test_unknown_structured_field_is_invalid_input():
    with pytest.raises(YviError) as raised:
        merge_constraints(ParsedConstraints(), {"topic": "x", "total_duration_minutes": 10, "colour": "red"})
    assert raised.value.code is ErrorCode.INVALID_INPUT
    assert "colour" in str(raised.value)


@pytest.mark.req("FR-5.1")
@pytest.mark.parametrize(
    ("text", "minutes"),
    [("2 hours", 120), ("1h30", 90), ("1 hour and 15 minutes", 75), ("half an hour", 30), ("45 min", 45)],
)
def test_duration_to_minutes(text, minutes):
    assert duration_to_minutes(text) == minutes


@pytest.mark.req("FR-5.1")
def test_duration_to_minutes_rejects_other_text():
    with pytest.raises(ValueError, match="not a duration"):
        duration_to_minutes("linear algebra")


@pytest.mark.req("FR-5.1")
@pytest.mark.parametrize(
    ("value", "code"),
    [
        ("Hindi", "hi"),
        ("bangla", "bn"),
        ("Mandarin", "zh"),
        ("ta", "ta"),
        ("en-US", "en"),
        ("Klingon", None),
        (None, None),
    ],
)
def test_normalize_language(value, code):
    assert normalize_language(value) == code
