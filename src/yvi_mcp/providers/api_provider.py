"""YouTube Data API v3 provider over a ``Transport`` (docs/contracts.md B6; IR-10, IR-11, NFR-SAFE-4/5).

``ApiYouTubeProvider`` builds one ``ApiCall`` per request, batches id lookups in 50s, follows
``nextPageToken`` until ``max_items``, and maps API JSON to the domain models. The same class is the live
provider (over ``LiveTransport``) and the fixture provider (over ``FixtureTransport``).
"""

# Owner: PK, Day 2

from __future__ import annotations

import math
import shlex
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Literal

from yvi_mcp.config import Settings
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
from yvi_mcp.parsing.durations import parse_iso8601_duration
from yvi_mcp.providers.base import ApiCall, Transport

BATCH = 50  # API maximum for id= lists and maxResults
MAX_PAGES = 4  # hard guard on any paged read: at most 200 items (FR-3.1)

PARTS = {
    "videos.list": "snippet,contentDetails,statistics,topicDetails,status",
    "channels.list": "snippet,contentDetails,statistics,topicDetails,brandingSettings",
    "playlistItems.list": "snippet,contentDetails",
    "playlists.list": "snippet,contentDetails,status",
    "subscriptions.list": "snippet",
    "videoCategories.list": "snippet",
    "search.list": "snippet",
    "playlists.insert": "snippet,status",
    "playlistItems.insert": "snippet",
}

READ_ONLY_HINT = "Server is in read-only mode (YVI_READ_ONLY=true)"


# --------------------------------------------------------------------------- JSON -> model helpers


def _int(value) -> int | None:
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _keywords(raw: str | None) -> list[str]:
    """brandingSettings.channel.keywords is space-separated with quoted phrases."""
    if not raw:
        return []
    try:
        return shlex.split(raw)
    except ValueError:  # unbalanced quotes
        return raw.replace('"', " ").split()


def video_from_json(item: dict) -> Video:
    snippet = item.get("snippet") or {}
    details = item.get("contentDetails") or {}
    stats = item.get("statistics") or {}
    status = item.get("status") or {}
    return Video(
        id=item["id"],
        title=snippet.get("title", ""),
        channel_id=snippet.get("channelId", ""),
        channel_title=snippet.get("channelTitle", ""),
        published_at=snippet["publishedAt"],
        duration_s=parse_iso8601_duration(details.get("duration")),
        category_id=snippet.get("categoryId"),
        tags=list(snippet.get("tags") or []),
        description=snippet.get("description", "") or "",
        default_language=snippet.get("defaultLanguage"),
        default_audio_language=snippet.get("defaultAudioLanguage"),
        topic_categories=list((item.get("topicDetails") or {}).get("topicCategories") or []),
        view_count=_int(stats.get("viewCount")),
        like_count=_int(stats.get("likeCount")),
        comment_count=_int(stats.get("commentCount")),
        privacy_status=status.get("privacyStatus", "public"),
        embeddable=bool(status.get("embeddable", True)),
        live_broadcast_content=snippet.get("liveBroadcastContent", "none") or "none",
    )


def channel_from_json(item: dict) -> Channel:
    snippet = item.get("snippet") or {}
    stats = item.get("statistics") or {}
    branding = (item.get("brandingSettings") or {}).get("channel") or {}
    custom_url = snippet.get("customUrl")
    hidden = bool(stats.get("hiddenSubscriberCount", False))
    return Channel(
        id=item["id"],
        title=snippet.get("title", ""),
        description=snippet.get("description", "") or "",
        handle=custom_url if custom_url and custom_url.startswith("@") else None,
        custom_url=custom_url,
        keywords=_keywords(branding.get("keywords")),
        topic_categories=list((item.get("topicDetails") or {}).get("topicCategories") or []),
        country=snippet.get("country") or branding.get("country"),
        default_language=snippet.get("defaultLanguage") or branding.get("defaultLanguage"),
        subscriber_count=None if hidden else _int(stats.get("subscriberCount")),
        hidden_subscriber_count=hidden,
        video_count=_int(stats.get("videoCount")),
        uploads_playlist_id=((item.get("contentDetails") or {}).get("relatedPlaylists") or {}).get("uploads"),
        published_at=snippet.get("publishedAt"),
    )


def playlist_from_json(item: dict) -> Playlist:
    snippet = item.get("snippet") or {}
    return Playlist(
        id=item["id"],
        title=snippet.get("title", ""),
        description=snippet.get("description", "") or "",
        item_count=_int((item.get("contentDetails") or {}).get("itemCount")),
        privacy_status=(item.get("status") or {}).get("privacyStatus", "private"),
    )


def playlist_item_from_json(item: dict) -> PlaylistItem:
    snippet = item.get("snippet") or {}
    video_id = (snippet.get("resourceId") or {}).get("videoId") or (item.get("contentDetails") or {}).get(
        "videoId", ""
    )
    return PlaylistItem(
        playlist_id=snippet.get("playlistId", ""),
        video_id=video_id,
        position=_int(snippet.get("position")) or 0,
        added_at=snippet.get("publishedAt"),  # when the item was added to the playlist
        title=snippet.get("title", ""),
        description=snippet.get("description", "") or "",
    )


def subscription_from_json(item: dict) -> Subscription:
    snippet = item.get("snippet") or {}
    return Subscription(
        channel_id=(snippet.get("resourceId") or {}).get("channelId", ""),
        title=snippet.get("title", ""),
        description=snippet.get("description", "") or "",
        subscribed_at=snippet.get("publishedAt"),
    )


def _rfc3339(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


# --------------------------------------------------------------------------- provider


class ApiYouTubeProvider:
    """``YouTubeProvider`` implementation that turns every method into ``ApiCall``s."""

    def __init__(self, transport: Transport, settings: Settings) -> None:
        self.transport = transport
        self.settings = settings
        # Playlists seen in the user's own my_playlists() list. Their items are read with OAuth, because
        # YouTube refuses an API-key (public) request for a private playlist, even the user's own.
        self._own_playlist_ids: set[str] = set()

    # ---- plumbing

    def _send(self, api_method: str, path: str, params: dict, *, user_scoped: bool = False) -> dict:
        params = {"part": PARTS[api_method], **{k: str(v) for k, v in params.items() if v is not None}}
        call = ApiCall(
            api_method=api_method, http_method="GET", path=path, params=params, user_scoped=user_scoped
        )
        return self.transport.send(call) or {}

    def _pages(
        self, api_method: str, path: str, params: dict, max_items: int, *, user_scoped: bool = False
    ) -> Iterator[dict]:
        """Yield items across pages, stopping at ``max_items``, never more pages than needed, and never more
        than ``MAX_PAGES`` pages whatever the caller asks for (FR-3.1)."""
        if max_items <= 0:
            return
        page_token: str | None = None
        produced = 0
        for _ in range(min(math.ceil(max_items / BATCH), MAX_PAGES)):
            page_params = {**params, "maxResults": min(BATCH, max_items - produced), "pageToken": page_token}
            data = self._send(api_method, path, page_params, user_scoped=user_scoped)
            for item in data.get("items") or []:
                yield item
                produced += 1
                if produced >= max_items:
                    return
            page_token = data.get("nextPageToken")
            if not page_token:
                return

    def _by_ids(self, api_method: str, path: str, ids: list[str]) -> dict[str, dict]:
        unique = list(dict.fromkeys(i for i in ids if i))
        found: dict[str, dict] = {}
        for start in range(0, len(unique), BATCH):
            batch = unique[start : start + BATCH]
            data = self._send(api_method, path, {"id": ",".join(batch)})
            for item in data.get("items") or []:
                found[item["id"]] = item
        return found

    def _ensure_writable(self) -> None:
        if self.settings.read_only:
            raise YviError(
                ErrorCode.INSUFFICIENT_SCOPE,
                "Writing to YouTube is disabled (read-only mode).",
                hint=READ_ONLY_HINT,
            )

    # ---- videos and channels

    def videos(self, ids: list[str]) -> list[Video]:
        found = self._by_ids("videos.list", "/videos", ids)
        return [video_from_json(found[i]) for i in dict.fromkeys(ids) if i in found]

    def liked_videos(self, max_items: int) -> list[Video]:
        items = self._pages("videos.list", "/videos", {"myRating": "like"}, max_items, user_scoped=True)
        return [video_from_json(item) for item in items]

    def channels(self, ids: list[str]) -> list[Channel]:
        found = self._by_ids("channels.list", "/channels", ids)
        return [channel_from_json(found[i]) for i in dict.fromkeys(ids) if i in found]

    def _one_channel(self, params: dict, *, user_scoped: bool = False) -> Channel | None:
        items = self._send("channels.list", "/channels", params, user_scoped=user_scoped).get("items") or []
        return channel_from_json(items[0]) if items else None

    def channel_by_handle(self, handle: str) -> Channel | None:
        handle = handle.strip()
        return self._one_channel({"forHandle": handle if handle.startswith("@") else f"@{handle}"})

    def channel_by_username(self, username: str) -> Channel | None:
        return self._one_channel({"forUsername": username.strip()})

    def my_channel(self) -> Channel | None:
        return self._one_channel({"mine": "true"}, user_scoped=True)

    # ---- playlists and subscriptions

    def playlist_items(self, playlist_id: str, max_items: int) -> list[PlaylistItem]:
        """Items of a playlist. The user's own playlists (from ``my_playlists``) are read signed in, so
        private ones work and the response is cached as personal data; any other playlist is a public read."""
        own = playlist_id in self._own_playlist_ids
        params = {"playlistId": playlist_id}
        items = self._pages("playlistItems.list", "/playlistItems", params, max_items, user_scoped=own)
        return [playlist_item_from_json(item) for item in items]

    def my_playlists(self, max_items: int) -> list[Playlist]:
        items = self._pages("playlists.list", "/playlists", {"mine": "true"}, max_items, user_scoped=True)
        playlists = [playlist_from_json(item) for item in items]
        self._own_playlist_ids.update(p.id for p in playlists)
        return playlists

    def my_subscriptions(self, max_items: int) -> list[Subscription]:
        params = {"mine": "true", "order": "relevance"}
        items = self._pages("subscriptions.list", "/subscriptions", params, max_items, user_scoped=True)
        return [subscription_from_json(item) for item in items]

    def video_categories(self, region: str) -> list[Category]:
        data = self._send("videoCategories.list", "/videoCategories", {"regionCode": region})
        return [
            Category(id=i["id"], title=(i.get("snippet") or {}).get("title", ""))
            for i in data.get("items") or []
        ]

    # ---- search (exactly one call)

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
        params: dict = {
            "q": query,
            "type": kind,
            "maxResults": max(1, min(BATCH, max_results)),
            "safeSearch": self.settings.safe_search,  # NFR-SAFE-4
            "order": order,
            "publishedAfter": _rfc3339(published_after) if published_after else None,
            "relevanceLanguage": relevance_language,
            "channelId": channel_id,
        }
        if kind == "video" and video_duration != "any":
            params["videoDuration"] = video_duration
        data = self._send("search.list", "/search", params)
        hits = []
        for item in data.get("items") or []:
            ident = item.get("id") or {}
            item_id = ident.get("videoId") if kind == "video" else ident.get("channelId")
            if not item_id:
                continue
            snippet = item.get("snippet") or {}
            hits.append(
                SearchHit(
                    kind=kind,
                    id=item_id,
                    title=snippet.get("title", ""),
                    channel_id=snippet.get("channelId", item_id if kind == "channel" else ""),
                    rank=len(hits) + 1,
                )
            )
        return hits

    # ---- writes (only services/playlist_creator.py may call these, NFR-SAFE-1)

    def insert_playlist(self, title: str, description: str, privacy_status: str) -> Playlist:
        self._ensure_writable()
        call = ApiCall(
            api_method="playlists.insert",
            http_method="POST",
            path="/playlists",
            params={"part": PARTS["playlists.insert"]},
            body={
                "snippet": {"title": title, "description": description},
                "status": {"privacyStatus": privacy_status},
            },
            user_scoped=True,
        )
        return playlist_from_json(self.transport.send(call))

    def insert_playlist_item(self, playlist_id: str, video_id: str, position: int) -> PlaylistItem:
        self._ensure_writable()
        call = ApiCall(
            api_method="playlistItems.insert",
            http_method="POST",
            path="/playlistItems",
            params={"part": PARTS["playlistItems.insert"]},
            body={
                "snippet": {
                    "playlistId": playlist_id,
                    "position": position,
                    "resourceId": {"kind": "youtube#video", "videoId": video_id},
                }
            },
            user_scoped=True,
        )
        return playlist_item_from_json(self.transport.send(call))
