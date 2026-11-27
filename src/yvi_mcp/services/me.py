"""The signed-in user's own YouTube data (docs/contracts.md B8; FR-3.1, FR-6.3).

``my_liked``, ``my_subscriptions`` and ``my_playlists`` back the ``youtube://me/...`` resources (MS) and
return view models with youtube.com links (IR-6). Each needs read access: the sign-in is checked first, so a
user who is not signed in gets ``AUTH_REQUIRED`` before any request is made. ``n`` is capped per source
(FR-3.1), and the provider never reads more than ``MAX_PAGES`` pages.
"""

# Owner: PK, Day 6

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel

from yvi_mcp.errors import ErrorCode, YviError
from yvi_mcp.server.context import AppContext
from yvi_mcp.server.schemas import VideoView
from yvi_mcp.services.lookup import to_video_view

# FR-3.1 defaults: 200 liked videos, 200 subscriptions, 20 playlists.
MAX_LIKED = 200
MAX_SUBSCRIPTIONS = 200
MAX_PLAYLISTS = 20


class SubscriptionView(BaseModel):
    channel_id: str
    title: str
    subscribed_at: datetime | None = None
    url: str


class PlaylistView(BaseModel):
    id: str
    title: str
    item_count: int | None = None
    privacy_status: str
    url: str


def _require_read(ctx: AppContext) -> None:
    """Fail with AUTH_REQUIRED (or the expiry message) before any request if the user is not signed in."""
    ctx.token_manager.access_token("read")


def _cap(n: int, limit: int) -> int:
    if type(n) is not int or n < 0:
        raise YviError(
            ErrorCode.INVALID_INPUT, "n must be a whole number, 0 or more", hint="Ask for 0-50 items."
        )
    return min(n, limit)


def my_liked(ctx: AppContext, n: int = 50) -> list[VideoView]:
    """The user's liked videos, most recent first as YouTube returns them (at most 200)."""
    count = _cap(n, MAX_LIKED)
    _require_read(ctx)
    return [to_video_view(ctx, video) for video in ctx.provider.liked_videos(count)]


def my_subscriptions(ctx: AppContext, n: int = 50) -> list[SubscriptionView]:
    """Channels the user subscribes to (at most 200)."""
    count = _cap(n, MAX_SUBSCRIPTIONS)
    _require_read(ctx)
    return [
        SubscriptionView(
            channel_id=s.channel_id,
            title=s.title,
            subscribed_at=s.subscribed_at,
            url=f"https://www.youtube.com/channel/{s.channel_id}",
        )
        for s in ctx.provider.my_subscriptions(count)
    ]


def my_playlists(ctx: AppContext, n: int = 50) -> list[PlaylistView]:
    """The user's own playlists (at most 20)."""
    count = _cap(n, MAX_PLAYLISTS)
    _require_read(ctx)
    return [
        PlaylistView(
            id=p.id,
            title=p.title,
            item_count=p.item_count,
            privacy_status=p.privacy_status,
            url=f"https://www.youtube.com/playlist?list={p.id}",
        )
        for p in ctx.provider.my_playlists(count)
    ]
