"""Duration values and display boundaries required by FR-5.3."""

import logging

import pytest

from yvi_mcp.parsing.durations import format_hms, parse_iso8601_duration


@pytest.mark.req("FR-5.3")
@pytest.mark.parametrize(
    ("duration", "expected"),
    [
        ("PT1H2M3S", 3723),
        ("PT45S", 45),
        ("PT7M", 420),
        ("PT2H", 7200),
        ("P1DT1H", 90_000),
        ("P2D", 172_800),
        ("P2DT3H4M5S", 183_845),
        ("PT0S", 0),
        ("P0D", 0),
        (None, None),
    ],
)
def test_converts_youtube_duration_to_whole_seconds(duration, expected):
    assert parse_iso8601_duration(duration) == expected


@pytest.mark.req("FR-5.3")
@pytest.mark.parametrize(
    "duration",
    ["", "abc", "P", "PT", "P1DT", "PT-3S", "PT0.5S", "P1M", "PT1S2M", "PT1S\n"],
)
def test_malformed_durations_return_none_and_log_at_debug(duration, caplog):
    with caplog.at_level(logging.DEBUG, logger="yvi_mcp.parsing.durations"):
        assert parse_iso8601_duration(duration) is None

    assert caplog.messages == ["Ignoring malformed YouTube duration"]


@pytest.mark.req("FR-5.3")
def test_unrepresentable_duration_component_returns_none(caplog):
    with caplog.at_level(logging.DEBUG, logger="yvi_mcp.parsing.durations"):
        assert parse_iso8601_duration(f"PT{'9' * 5000}S") is None

    assert caplog.messages == ["Ignoring YouTube duration with an oversized component"]


@pytest.mark.req("FR-5.3")
@pytest.mark.parametrize(
    ("seconds", "expected"),
    [
        (0, "0:00"),
        (5, "0:05"),
        (59, "0:59"),
        (60, "1:00"),
        (3599, "59:59"),
        (3600, "1:00:00"),
        (3723, "1:02:03"),
        (90_000, "25:00:00"),
    ],
)
def test_formats_duration_at_minute_hour_and_day_boundaries(seconds, expected):
    assert format_hms(seconds) == expected


@pytest.mark.req("FR-5.3")
def test_rejects_negative_seconds_for_display():
    with pytest.raises(ValueError, match="seconds must be non-negative"):
        format_hms(-1)
