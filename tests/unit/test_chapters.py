"""Chapters from video descriptions, following YouTube's rules (FR-8.4)."""

import pytest

from yvi_mcp.models import Chapter
from yvi_mcp.parsing.chapters import parse_chapters

VALID = """Learn vectors from scratch.

0:00 Intro
1:15 - What is a vector
(4:30) Adding vectors
• 10:05 | Dot product
Thanks for watching!
"""


@pytest.mark.req("FR-8.4")
def test_valid_list():
    assert parse_chapters(VALID) == [
        Chapter(start_s=0, title="Intro"),
        Chapter(start_s=75, title="What is a vector"),
        Chapter(start_s=270, title="Adding vectors"),
        Chapter(start_s=605, title="Dot product"),
    ]


@pytest.mark.req("FR-8.4")
def test_first_timestamp_not_zero_gives_no_chapters():
    assert parse_chapters("0:05 Intro\n1:00 Middle\n2:00 End") == []


@pytest.mark.req("FR-8.4")
def test_fewer_than_three_gives_no_chapters():
    assert parse_chapters("0:00 Intro\n1:00 End") == []


@pytest.mark.req("FR-8.4")
def test_non_ascending_gives_no_chapters():
    assert parse_chapters("0:00 Intro\n2:00 Second\n1:00 Third") == []


@pytest.mark.req("FR-8.4")
def test_chapter_shorter_than_10_seconds_gives_no_chapters():
    assert parse_chapters("0:00 Intro\n0:09 Too soon\n1:00 End") == []


@pytest.mark.req("FR-8.4")
def test_hours_minutes_seconds():
    assert parse_chapters("0:00:00 Start\n0:45:00 Middle\n1:02:03 Late") == [
        Chapter(start_s=0, title="Start"),
        Chapter(start_s=2700, title="Middle"),
        Chapter(start_s=3723, title="Late"),
    ]


@pytest.mark.req("FR-8.4")
@pytest.mark.parametrize("description", [None, "", "No timestamps here."])
def test_no_description_or_no_timestamps(description):
    assert parse_chapters(description) == []


@pytest.mark.req("FR-8.4")
def test_lines_without_title_or_with_bad_timestamp_are_skipped():
    assert parse_chapters("0:00 Intro\n0:30\n0:75 Not a time\n1:00 Middle\n2:00 End") == [
        Chapter(start_s=0, title="Intro"),
        Chapter(start_s=60, title="Middle"),
        Chapter(start_s=120, title="End"),
    ]
