"""Playlist statistics for SK-1 step 5 (SK-1.3): from a stored plan or from an existing YouTube playlist.

Reports count, total duration, distinct channels, category mix (percent), mean and maximum video length, and,
for a plan, the constraint checks. This module only reads from YouTube.
"""

# Owner: SH, Day 7

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING
from urllib.parse import parse_qs, urlsplit

from yvi_mcp.errors import ErrorCode, YviError
from yvi_mcp.server.schemas import PlaylistAnalysis
from yvi_mcp.services.playlist_planner import build_checks

if TYPE_CHECKING:
    from yvi_mcp.server.context import AppContext

MAX_PLAYLIST_ITEMS = 50
UNKNOWN_CATEGORY = "Unknown"
_PLAYLIST_ID = re.compile(r"[A-Za-z0-9_-]{10,64}")
_YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"}
_REF_HINT = "Paste a playlist URL with list=..., or a playlist ID"


@dataclass(frozen=True)
class _Entry:
    duration_s: int | None
    channel_id: str
    category: str


def parse_playlist_ref(ref: str) -> str:
    """The playlist ID from a bare ID or a YouTube URL with ``list=``; ``INVALID_INPUT`` otherwise."""
    ref = (ref or "").strip()
    if len(ref) > 500:
        raise YviError(ErrorCode.INVALID_INPUT, "playlist_ref must be at most 500 characters", hint=_REF_HINT)
    if _PLAYLIST_ID.fullmatch(ref):
        return ref
    try:
        url = urlsplit(ref if "://" in ref else f"https://{ref}")
    except ValueError:
        url = None
    if url is not None and url.scheme in ("http", "https") and url.netloc.lower() in _YOUTUBE_HOSTS:
        values = parse_qs(url.query).get("list", [])
        if len(values) == 1 and _PLAYLIST_ID.fullmatch(values[0]):
            return values[0]
    raise YviError(ErrorCode.INVALID_INPUT, "playlist_ref must be a YouTube playlist", hint=_REF_HINT)


def metrics(entries: Sequence[_Entry]) -> dict:
    """Count, total, distinct channels, category mix (percent of videos) and mean/max duration."""
    durations = [e.duration_s for e in entries if e.duration_s is not None]
    categories = Counter(e.category for e in entries)
    count = len(entries)
    return {
        "count": count,
        "total_duration_s": sum(durations),
        "distinct_channels": len({e.channel_id for e in entries}),
        "category_mix": {
            name: 100 * n / count for name, n in sorted(categories.items(), key=lambda kv: (-kv[1], kv[0]))
        },
        "mean_duration_s": sum(durations) / len(durations) if durations else None,
        "max_duration_s": max(durations) if durations else None,
    }


def _from_plan(ctx: AppContext, plan_id: str) -> PlaylistAnalysis:
    plan = ctx.plan_store.get(plan_id)
    if plan is None:
        raise YviError(
            ErrorCode.NOT_FOUND, f"plan_id: plan {plan_id} not found", hint="call plan_playlist again"
        )
    if plan.state == "expired":
        raise YviError(
            ErrorCode.CONFIRMATION_REQUIRED,
            f"plan_id: plan {plan_id} has expired",
            hint="call plan_playlist again",
        )
    entries = [
        _Entry(item.video.duration_s, item.video.channel_id, item.video.category_name or UNKNOWN_CATEGORY)
        for item in plan.items
    ]
    return PlaylistAnalysis(**metrics(entries), constraint_checks=build_checks(plan.constraints, plan.items))


def _from_playlist(ctx: AppContext, playlist_ref: str) -> PlaylistAnalysis:
    playlist_id = parse_playlist_ref(playlist_ref)
    items = ctx.provider.playlist_items(playlist_id, MAX_PLAYLIST_ITEMS)
    ids = [item.video_id for item in items]
    found = {video.id: video for video in ctx.provider.videos(ids)} if ids else {}
    entries = [
        _Entry(video.duration_s, video.channel_id, ctx.category_name(video.category_id) or UNKNOWN_CATEGORY)
        for video_id in ids
        if (video := found.get(video_id)) is not None
    ]
    warnings = []
    if missing := len(ids) - len(entries):
        warnings.append(
            f"{missing} of {len(ids)} videos are private, deleted or unavailable and were skipped"
        )
    if len(items) == MAX_PLAYLIST_ITEMS:
        warnings.append(f"At most {MAX_PLAYLIST_ITEMS} videos are read; a longer playlist was cut there")
    return PlaylistAnalysis(**metrics(entries), warnings=warnings)


def analyse_playlist(
    ctx: AppContext, plan_id: str | None = None, playlist_ref: str | None = None
) -> PlaylistAnalysis:
    """Statistics for exactly one of a stored plan (``plan_id``) or a YouTube playlist (``playlist_ref``)."""
    plan_id = plan_id or None
    playlist_ref = playlist_ref or None
    if (plan_id is None) == (playlist_ref is None):
        raise YviError(
            ErrorCode.INVALID_INPUT,
            "plan_id or playlist_ref: give exactly one",
            hint="Pass the plan_id from plan_playlist, or a playlist URL or ID, but not both",
        )
    if plan_id is not None:
        return _from_plan(ctx, plan_id)
    return _from_playlist(ctx, playlist_ref)
