"""Read chapters from a video description using YouTube's rules (FR-8.4).

YouTube shows chapters only when the first timestamp is 0:00, there are at least 3 of them, they ascend, and
each chapter lasts at least 10 seconds. If the description breaks any rule there are no chapters, so we
return ``[]``.
"""

# Owner: SH, Day 2

import re

from yvi_mcp.models import Chapter

MIN_CHAPTERS = 3
MIN_CHAPTER_SECONDS = 10

_LINE = re.compile(
    r"^\s*(?:[-*•]\s*)?[(\[]?(?P<ts>(?:\d{1,2}:)?\d{1,2}:\d{2})[)\]]?\s*(?:[-–—:|.]\s*)?(?P<title>.*?)\s*$"
)


def _seconds(timestamp: str) -> int | None:
    parts = [int(part) for part in timestamp.split(":")]
    if any(part >= 60 for part in parts[1:]):
        return None
    total = 0
    for part in parts:
        total = total * 60 + part
    return total


def parse_chapters(description: str | None) -> list[Chapter]:
    """Return the chapters listed in ``description``, or ``[]`` if it has no valid chapter list."""
    chapters: list[Chapter] = []
    for line in (description or "").splitlines():
        match = _LINE.match(line)
        if match is None or not match["title"]:
            continue
        start = _seconds(match["ts"])
        if start is None:
            continue
        chapters.append(Chapter(start_s=start, title=match["title"]))

    if len(chapters) < MIN_CHAPTERS or chapters[0].start_s != 0:
        return []
    for previous, current in zip(chapters, chapters[1:], strict=False):
        if current.start_s - previous.start_s < MIN_CHAPTER_SECONDS:
            return []
    return chapters
