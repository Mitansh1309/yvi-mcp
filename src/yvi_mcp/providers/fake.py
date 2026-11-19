"""In-memory ``YouTubeProvider`` for service unit tests (docs/contracts.md B6, CON-8).

Holds models in dicts, records every call in ``calls`` and can be told to fail specific methods::

    fake = FakeYouTubeProvider(videos=[v1, v2], fail={"search": YviError(ErrorCode.QUOTA_EXCEEDED, ...)})

``fail`` keys are provider method names (``"videos"``, ``"search"``, ``"insert_playlist"``...).
``search_results`` maps a query string to the hits returned for it; unknown queries return ``[]``.
"""

# Owner: PK, Day 2

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from typing import Literal

from yvi_mcp.errors import ErrorCode, YviError
from yvi_mcp.models import (
    Category,
    Channel,
    Playlist,
    PlaylistItem,
    SearchHit,
    Subscription,
    Video,
)


class FakeYouTubeProvider:
    def __init__(
        self,
        videos: Iterable[Video] = (),
        channels: Iterable[Channel] = (),
        playlists: Iterable[Playlist] = (),
        subscriptions: Iterable[Subscription] = (),
        liked: Iterable[Video] = (),
        categories: Iterable[Category] = (),
        search_results: dict[str, list[SearchHit]] | None = None,
        fail: dict[str, YviError] | None = None,
        *,
        playlist_items: dict[str, list[PlaylistItem]] | None = None,
        usernames: dict[str, str] | None = None,
        me: Channel | None = None,
        read_only: bool = False,
    ) -> None:
        self.videos_by_id: dict[str, Video] = {v.id: v for v in videos}
        self.channels_by_id: dict[str, Channel] = {c.id: c for c in channels}
        self.playlists: dict[str, Playlist] = {p.id: p for p in playlists}
        self.subscriptions: list[Subscription] = list(subscriptions)
        self.liked: list[Video] = list(liked)
        self.categories: list[Category] = list(categories)
        self.search_results: dict[str, list[SearchHit]] = dict(search_results or {})
        self.fail: dict[str, YviError] = dict(fail or {})
        self.items: dict[str, list[PlaylistItem]] = {k: list(v) for k, v in (playlist_items or {}).items()}
        self.usernames: dict[str, str] = dict(usernames or {})  # username -> channel id
        self.me = me
        self.read_only = read_only
        self.calls: list[tuple[str, dict]] = []
        self._next_playlist = 1

    # ---- helpers

    def _record(self, method: str, **kwargs) -> None:
        self.calls.append((method, kwargs))
        if method in self.fail:
            raise self.fail[method]

    def call_count(self, method: str) -> int:
        return sum(1 for name, _ in self.calls if name == method)

    # ---- reads

    def videos(self, ids: list[str]) -> list[Video]:
        self._record("videos", ids=list(ids))
        return [self.videos_by_id[i] for i in dict.fromkeys(ids) if i in self.videos_by_id]

    def liked_videos(self, max_items: int) -> list[Video]:
        self._record("liked_videos", max_items=max_items)
        return self.liked[: max(0, max_items)]

    def channels(self, ids: list[str]) -> list[Channel]:
        self._record("channels", ids=list(ids))
        return [self.channels_by_id[i] for i in dict.fromkeys(ids) if i in self.channels_by_id]

    def channel_by_handle(self, handle: str) -> Channel | None:
        self._record("channel_by_handle", handle=handle)
        wanted = "@" + handle.strip().lstrip("@").lower()
        return next((c for c in self.channels_by_id.values() if (c.handle or "").lower() == wanted), None)

    def channel_by_username(self, username: str) -> Channel | None:
        self._record("channel_by_username", username=username)
        channel_id = self.usernames.get(username.strip())
        return self.channels_by_id.get(channel_id) if channel_id else None

    def my_channel(self) -> Channel | None:
        self._record("my_channel")
        return self.me

    def playlist_items(self, playlist_id: str, max_items: int) -> list[PlaylistItem]:
        self._record("playlist_items", playlist_id=playlist_id, max_items=max_items)
        return self.items.get(playlist_id, [])[: max(0, max_items)]

    def my_playlists(self, max_items: int) -> list[Playlist]:
        self._record("my_playlists", max_items=max_items)
        return list(self.playlists.values())[: max(0, max_items)]

    def my_subscriptions(self, max_items: int) -> list[Subscription]:
        self._record("my_subscriptions", max_items=max_items)
        return self.subscriptions[: max(0, max_items)]

    def video_categories(self, region: str) -> list[Category]:
        self._record("video_categories", region=region)
        return list(self.categories)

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
        self._record(
            "search",
            query=query,
            kind=kind,
            max_results=max_results,
            published_after=published_after,
            relevance_language=relevance_language,
            video_duration=video_duration,
            channel_id=channel_id,
            order=order,
        )
        hits = [h for h in self.search_results.get(query, []) if h.kind == kind]
        return hits[: max(1, min(50, max_results))]

    # ---- writes

    def _ensure_writable(self) -> None:
        if self.read_only:
            raise YviError(
                ErrorCode.INSUFFICIENT_SCOPE,
                "Writing to YouTube is disabled (read-only mode).",
                hint="Server is in read-only mode (YVI_READ_ONLY=true)",
            )

    def insert_playlist(self, title: str, description: str, privacy_status: str) -> Playlist:
        self._record("insert_playlist", title=title, description=description, privacy_status=privacy_status)
        self._ensure_writable()
        playlist = Playlist(
            id=f"PLFAKE{self._next_playlist:06d}",
            title=title,
            description=description,
            item_count=0,
            privacy_status=privacy_status,
        )
        self._next_playlist += 1
        self.playlists[playlist.id] = playlist
        self.items[playlist.id] = []
        return playlist

    def insert_playlist_item(self, playlist_id: str, video_id: str, position: int) -> PlaylistItem:
        self._record("insert_playlist_item", playlist_id=playlist_id, video_id=video_id, position=position)
        self._ensure_writable()
        if playlist_id not in self.playlists:
            raise YviError(ErrorCode.NOT_FOUND, "Playlist not found.", hint="Create the playlist first.")
        if video_id not in self.videos_by_id:
            raise YviError(
                ErrorCode.NOT_FOUND, "Video not found, private or deleted.", hint="Check the video ID."
            )
        items = self.items.setdefault(playlist_id, [])
        item = PlaylistItem(playlist_id=playlist_id, video_id=video_id, position=position, added_at=None)
        items.insert(min(position, len(items)), item)
        for index, existing in enumerate(items):
            items[index] = existing.model_copy(update={"position": index})
        playlist = self.playlists[playlist_id]
        self.playlists[playlist_id] = playlist.model_copy(update={"item_count": len(items)})
        return items[min(position, len(items) - 1)]
