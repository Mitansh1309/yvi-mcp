"""Provider and transport protocols, plus clocks (docs/contracts.md B6, IR-10, CON-8).

Every YouTube request is an ``ApiCall`` sent through a ``Transport``. Services depend only on the
``YouTubeProvider`` protocol, so tests can swap in the fake provider or the fixture transport.
"""

# Owner: PK, Day 1

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Literal, Protocol, runtime_checkable

from yvi_mcp.models import (
    Category,
    Channel,
    Playlist,
    PlaylistItem,
    SearchHit,
    Subscription,
    Video,
)


@dataclass(frozen=True)
class ApiCall:
    """One HTTP request to YouTube."""

    api_method: str  # e.g. "videos.list", "playlistItems.insert"
    http_method: str  # "GET" | "POST"
    path: str  # e.g. "/videos"
    params: dict[str, str] = field(default_factory=dict)  # query params, without key/access token
    body: dict | None = None
    user_scoped: bool = False  # True for mine=/myRating=/inserts (needs OAuth)


@runtime_checkable
class Transport(Protocol):
    def send(self, call: ApiCall) -> dict:
        """Return the parsed JSON response or raise ``YviError``."""
        ...


@runtime_checkable
class Clock(Protocol):
    def now(self) -> datetime:
        """Current time, timezone-aware UTC."""
        ...


class SystemClock:
    """The real clock."""

    def now(self) -> datetime:
        return datetime.now(UTC)


class FixedClock:
    """A controllable clock for tests. ``now()`` returns the set time until it is changed."""

    def __init__(self, start: datetime) -> None:
        self._now = _require_aware(start)

    def now(self) -> datetime:
        return self._now

    def set(self, value: datetime) -> None:
        self._now = _require_aware(value)

    def advance(self, delta: timedelta) -> datetime:
        self._now = self._now + delta
        return self._now


def _require_aware(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("FixedClock needs a timezone-aware datetime")
    return value.astimezone(UTC)


@runtime_checkable
class YouTubeProvider(Protocol):
    def videos(self, ids: list[str]) -> list[Video]:
        """Batches of 50, keeps input order, skips missing."""
        ...

    def liked_videos(self, max_items: int) -> list[Video]:
        """videos.list myRating=like."""
        ...

    def channels(self, ids: list[str]) -> list[Channel]: ...

    def channel_by_handle(self, handle: str) -> Channel | None:
        """channels.list forHandle."""
        ...

    def channel_by_username(self, username: str) -> Channel | None:
        """channels.list forUsername."""
        ...

    def my_channel(self) -> Channel | None:
        """channels.list mine=true."""
        ...

    def playlist_items(self, playlist_id: str, max_items: int) -> list[PlaylistItem]: ...

    def my_playlists(self, max_items: int) -> list[Playlist]: ...

    def my_subscriptions(self, max_items: int) -> list[Subscription]: ...

    def video_categories(self, region: str) -> list[Category]: ...

    def search(
        self,
        query: str,
        kind: Literal["video", "channel"],
        max_results: int = 50,
        *,
        published_after: datetime | None = None,
        relevance_language: str | None = None,
        video_duration: Literal["any", "short", "medium", "long"] = "any",
        channel_id: str | None = None,
        order: str = "relevance",
    ) -> list[SearchHit]:
        """Exactly ONE search.list call, at most 50 results."""
        ...

    def insert_playlist(self, title: str, description: str, privacy_status: str) -> Playlist: ...

    def insert_playlist_item(self, playlist_id: str, video_id: str, position: int) -> PlaylistItem: ...
