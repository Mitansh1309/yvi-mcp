"""Look up videos and channels from any reference, and run plain filtered searches (FR-8.1–FR-8.5, CON-7).

Every function takes the ``AppContext`` first and returns a ``server.schemas`` model without a
``summary``; the tool layer adds the summary and quota. This module only reads from YouTube.
"""

# Owner: SH, Day 3

from __future__ import annotations

from datetime import UTC, date, datetime, time
from typing import TYPE_CHECKING, Literal

from yvi_mcp.errors import ErrorCode, YviError
from yvi_mcp.models import Channel, Video
from yvi_mcp.parsing.chapters import parse_chapters
from yvi_mcp.parsing.languages import normalize_language
from yvi_mcp.parsing.urls import ParsedRef, parse_channel_ref, parse_ref, parse_video_ref
from yvi_mcp.server.schemas import (
    ChannelDetailsResult,
    ChannelView,
    ItemError,
    RankedVideo,
    ResolveResult,
    SearchResult,
    VideoDetailsResult,
    VideoView,
)

if TYPE_CHECKING:
    from yvi_mcp.server.context import AppContext

CHANNEL_NOT_FOUND_HINT = "Check the handle or paste the channel URL"
VIDEO_NOT_FOUND = "Video not found, private or deleted"
FILTERED_SEARCH_RESULTS = 50

type Via = Literal["id", "url", "handle", "username", "custom_search"]


def _channel_not_found(ref: str) -> YviError:
    return YviError(ErrorCode.NOT_FOUND, f"Channel not found: {ref}", hint=CHANNEL_NOT_FOUND_HINT)


def _id_via(ref: str, parsed: ParsedRef) -> Via:
    return "id" if ref.strip() == parsed.value else "url"


def _find_channel(ctx: AppContext, parsed: ParsedRef) -> tuple[Channel, Via]:
    """Fetch the channel a parsed channel reference points to (one API call, or one search for /c/ names)."""
    provider = ctx.provider
    if parsed.form == "handle":
        channel, via = provider.channel_by_handle(parsed.value), "handle"
    elif parsed.form == "username":
        channel, via = provider.channel_by_username(parsed.value), "username"
    elif parsed.form == "custom":
        hits = provider.search(parsed.value, kind="channel", max_results=1)
        found = provider.channels([hits[0].id]) if hits else []
        channel, via = (found[0] if found else None), "custom_search"
    else:
        found = provider.channels([parsed.value])
        channel, via = (found[0] if found else None), "id"
    if channel is None:
        raise _channel_not_found(parsed.value)
    return channel, via


def resolve(ctx: AppContext, ref: str, expect: Literal["video", "channel"] | None = None) -> ResolveResult:
    """Turn a URL, handle, username, custom URL or id into a canonical id and URL (FR-8.1, FR-8.2).

    Video ids and channel ids are resolved locally with no API call. Handles and usernames take one channels
    call; ``/c/`` names take one channel search.
    """
    parsed = parse_ref(ref, expect=expect)
    if parsed.kind == "video":
        return ResolveResult(
            kind="video",
            id=parsed.value,
            url=f"https://www.youtube.com/watch?v={parsed.value}",
            via=_id_via(ref, parsed),
        )
    if parsed.form == "channel_id":
        return ResolveResult(
            kind="channel",
            id=parsed.value,
            url=f"https://www.youtube.com/channel/{parsed.value}",
            via=_id_via(ref, parsed),
        )
    channel, via = _find_channel(ctx, parsed)
    return ResolveResult(kind="channel", id=channel.id, url=channel.url, via=via)


def to_video_view(ctx: AppContext, video: Video, description_chars: int = 1000) -> VideoView:
    """A ``VideoView`` with url, h:mm:ss duration, category, chapters and a short description (FR-8.4)."""
    return VideoView.from_video(
        video,
        description_chars=description_chars,
        category_name=ctx.category_name(video.category_id),
        chapters=parse_chapters(video.description),
    )


def _status_warning(video: Video) -> str | None:
    """A warning for videos that cannot be watched normally: not public, live or upcoming (FR-8.5)."""
    if video.live_broadcast_content != "none":
        return f"{video.id} is {video.live_broadcast_content}, so it has no fixed duration yet."
    if video.privacy_status != "public":
        return f"{video.id} is {video.privacy_status}, not public."
    return None


def get_video_details(ctx: AppContext, refs: list[str], description_chars: int = 1000) -> VideoDetailsResult:
    """Details for up to 50 videos in one batched call, with one ``ItemError`` per bad ref (FR-8.4, FR-8.5).

    Invalid refs never reach the API. Missing ids become ``NOT_FOUND``. Non-public and live or upcoming videos
    are still returned, each with a warning.
    """
    errors: list[ItemError] = []
    ids_by_ref: dict[str, str] = {}
    for ref in refs:
        try:
            ids_by_ref[ref] = parse_video_ref(ref).value
        except YviError as err:
            errors.append(ItemError(ref=ref, code=err.code.value, message=err.message))

    wanted = list(dict.fromkeys(ids_by_ref.values()))
    found = {video.id: video for video in ctx.provider.videos(wanted)} if wanted else {}

    videos: list[VideoView] = []
    warnings: list[str] = []
    seen: set[str] = set()
    for ref, video_id in ids_by_ref.items():
        video = found.get(video_id)
        if video is None:
            errors.append(ItemError(ref=ref, code=ErrorCode.NOT_FOUND.value, message=VIDEO_NOT_FOUND))
            continue
        if video_id in seen:
            continue
        seen.add(video_id)
        videos.append(to_video_view(ctx, video, description_chars))
        if warning := _status_warning(video):
            warnings.append(warning)
    return VideoDetailsResult(videos=videos, errors=errors, warnings=warnings)


def get_channel_details(ctx: AppContext, ref: str, recent_uploads: int = 10) -> ChannelDetailsResult:
    """A channel and its most recent uploads, via the uploads playlist and one ``videos`` call (FR-8)."""
    channel, _ = _find_channel(ctx, parse_channel_ref(ref))
    uploads: list[VideoView] = []
    if recent_uploads > 0 and channel.uploads_playlist_id:
        items = ctx.provider.playlist_items(channel.uploads_playlist_id, recent_uploads)
        ids = list(dict.fromkeys(item.video_id for item in items))[:recent_uploads]
        if ids:
            by_id = {video.id: video for video in ctx.provider.videos(ids)}
            uploads = [to_video_view(ctx, by_id[i]) for i in ids if i in by_id]
    return ChannelDetailsResult(channel=ChannelView.from_channel(channel), recent_uploads=uploads)
