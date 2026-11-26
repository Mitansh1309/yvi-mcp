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
from yvi_mcp.quota.guard import tz_abbreviation
from yvi_mcp.server.schemas import (
    AuthStatus,
    ChannelView,
    ItemError,
    QuotaStatus,
    RankedChannel,
    RankedVideo,
    VideoView,
)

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


DETAILS_HEADER = (
    "| # | Title | Channel | Length | Published | Category | Chapters | Link |\n"
    "|---|---|---|---|---|---|---|---|"
)


def details_table(videos: Sequence[VideoView]) -> str:
    """Compact table for ``get_video_details`` and channel uploads: no descriptions, chapter count only."""
    if not videos:
        return "_No videos._"
    rows = [DETAILS_HEADER]
    for n, v in enumerate(videos, start=1):
        title, channel = escape_cell(v.title), escape_cell(v.channel_title, 40)
        rows.append(
            f"| {n} | {title} | {channel} | {hms(v.duration_s)} | {v.published_at:%Y-%m-%d} "
            f"| {escape_cell(v.category_name, 30) or '-'} | {len(v.chapters)} | [watch]({v.url}) |"
        )
    return "\n".join(rows)


def item_errors(errors: Sequence[ItemError]) -> str:
    if not errors:
        return ""
    lines = ["**Could not fetch:**"]
    lines += [f"- `{escape_cell(e.ref, 60)}`: {e.code}: {escape_cell(e.message, 120)}" for e in errors]
    return "\n".join(lines)


def warning_lines(warnings: Sequence[str]) -> str:
    return "\n".join(f"> ⚠ {escape_cell(w, 200)}" for w in warnings)


def channel_line(channel: ChannelView) -> str:
    subs = "hidden" if channel.subscriber_count is None else f"{channel.subscriber_count:,}"
    videos = "?" if channel.video_count is None else f"{channel.video_count:,}"
    handle = f" ({channel.handle})" if channel.handle else ""
    return (
        f"**{escape_cell(channel.title)}**{handle}: {subs} subscribers, {videos} videos. "
        f"[channel]({channel.url})"
    )


def quota_summary(status: QuotaStatus) -> str:
    rows = ["| Bucket | Used | Remaining | Reserve | Budget | Daily limit |", "|---|---|---|---|---|---|"]
    for b in status.buckets:
        flag = " (exhausted)" if b.exhausted else ""
        rows.append(
            f"| {b.name}{flag} | {b.used:,} | {b.remaining:,} | {b.reserved:,} | {b.budget:,} | {b.limit:,} |"
        )
    local = status.resets_at_local
    parts = [
        f"Quota model: **{status.model}**.",
        "\n".join(rows),
        f"Resets at {local:%H:%M} {tz_abbreviation(local)} "
        f"({status.resets_at_utc:%H:%M} UTC, midnight Pacific).",
    ]
    if status.top_calls:
        top = ["Most expensive calls today:"]
        top += [f"- {c.tool_name}: {c.units} units, {c.search_calls} searches" for c in status.top_calls]
        parts.append("\n".join(top))
    return "\n\n".join(parts)


SCOPE_PREFIX = "https://www.googleapis.com/auth/"


def auth_table(status: AuthStatus) -> str:
    """Sign-in state for ``auth_status`` (FR-6.4). Built only from AuthStatus fields, which hold no tokens."""
    channel = {True: "yes", False: "no", None: "unknown"}[status.has_channel]
    scopes = ", ".join(s.removeprefix(SCOPE_PREFIX) for s in status.scopes) or "-"
    expiry = f"{status.token_expiry:%Y-%m-%d %H:%M} UTC" if status.token_expiry else "-"
    rows = [
        ("Mode", status.mode),
        ("Signed in", "yes" if status.authorised else "no"),
        ("Scopes", scopes),
        ("YouTube channel", channel if status.authorised else "-"),
        ("Access token expires", expiry),
        ("Token storage", status.storage),
    ]
    table = "\n".join(["| | |", "|---|---|", *[f"| {label} | {value} |" for label, value in rows]])
    if not status.authorised:
        table += "\n\nNot signed in. Run `uv run yvi-mcp auth login` in a terminal to sign in."
    return table


def with_attribution(*parts: str) -> str:
    """Join summary parts under the attribution line."""
    return "\n\n".join([ATTRIBUTION, *[p for p in parts if p]])


def error_text(err: YviError) -> str:
    """Text shown to users for an error (IR-4): ``CODE: message Next step: hint``."""
    return str(err)
