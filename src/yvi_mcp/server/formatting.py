"""Markdown summaries for tool results (docs/contracts.md B8; IR-2, IR-3, IR-6).

- The first line always says the data is from YouTube; every row links to youtube.com (IR-6).
- Titles and other YouTube text are stripped of newlines and ``|`` and cut to 90 characters.
- Descriptions never appear in summaries (NFR-SEC-4: untrusted text stays in structured fields).
"""

# Owner: MS, Day 3

from __future__ import annotations

import re
from collections.abc import Sequence

from yvi_mcp.errors import YviError
from yvi_mcp.parsing.durations import format_hms
from yvi_mcp.server.schemas import RankedChannel, RankedVideo

ATTRIBUTION = "Data from YouTube; links open youtube.com."
VIDEO_HEADER = "| # | Title | Channel | Length | Published | Link | Why |\n|---|---|---|---|---|---|---|"
CHANNEL_HEADER = "| # | Channel | Subscribers | Videos | Link | Why |\n|---|---|---|---|---|---|"

_WS = re.compile(r"\s+")


def attribution_line() -> str:
    return ATTRIBUTION


def escape_cell(text: str | None, limit: int = 90) -> str:
    """One table cell: no newlines or pipes, whitespace collapsed, at most ``limit`` characters."""
    text = _WS.sub(" ", (text or "").replace("|", "/")).strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def hms(seconds: int | None) -> str:
    return "?" if seconds is None else format_hms(max(0, int(seconds)))


def _count(value: int | None) -> str:
    return "hidden" if value is None else f"{value:,}"


def video_table(items: Sequence[RankedVideo]) -> str:
    if not items:
        return "_No videos._"
    rows = [VIDEO_HEADER]
    for item in items:
        v = item.video
        why = escape_cell("; ".join(item.reasons), 140) or "-"
        title, channel = escape_cell(v.title), escape_cell(v.channel_title, 40)
        rows.append(
            f"| {item.rank} | {title} | {channel} | {hms(v.duration_s)} "
            f"| {v.published_at:%Y-%m-%d} | [watch]({v.url}) | {why} |"
        )
    return "\n".join(rows)


def channel_table(items: Sequence[RankedChannel]) -> str:
    if not items:
        return "_No channels._"
    rows = [CHANNEL_HEADER]
    for item in items:
        c = item.channel
        why = escape_cell("; ".join(item.reasons), 140) or "-"
        subs, count = _count(c.subscriber_count), _count(c.video_count)
        rows.append(
            f"| {item.rank} | {escape_cell(c.title)} | {subs} | {count} | [channel]({c.url}) | {why} |"
        )
    return "\n".join(rows)


def with_attribution(*parts: str) -> str:
    """Join summary parts under the attribution line."""
    return "\n\n".join([ATTRIBUTION, *[p for p in parts if p]])


def error_text(err: YviError) -> str:
    """Text shown to users for an error (IR-4): ``CODE: message Next step: hint``."""
    return str(err)
