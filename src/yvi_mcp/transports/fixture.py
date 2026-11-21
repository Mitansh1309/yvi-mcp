"""Simulate the YouTube Data API over synthetic, in-memory data (B10)."""

# Owner: SS, Day 3

import hashlib
import json
import re
from collections import Counter, OrderedDict
from collections.abc import Iterable, Iterator
from copy import deepcopy
from datetime import datetime
from importlib.resources import files
from itertools import count
from threading import Lock
from typing import Any

from yvi_mcp.errors import YviError
from yvi_mcp.models import normalise_language
from yvi_mcp.parsing.durations import parse_iso8601_duration
from yvi_mcp.providers.base import ApiCall
from yvi_mcp.providers.errors import map_api_error
from yvi_mcp.services.text import tokenize

type JsonObject = dict[str, Any]
type PageKey = tuple[str, tuple[tuple[str, str], ...]]

_LIST_KINDS = {
    "videos.list": "youtube#videoListResponse",
    "channels.list": "youtube#channelListResponse",
    "playlists.list": "youtube#playlistListResponse",
    "playlistItems.list": "youtube#playlistItemListResponse",
    "subscriptions.list": "youtube#subscriptionListResponse",
    "videoCategories.list": "youtube#videoCategoryListResponse",
    "search.list": "youtube#searchListResponse",
}
_PAGE_TOKEN = re.compile(r"P([1-9][0-9]{0,8})(?:_([1-9][0-9]{0,8}))?")
_INSERTED_AT = "2026-11-21T12:00:00Z"
_SEARCH_SNIPPET_FIELDS = (
    "publishedAt",
    "channelId",
    "title",
    "description",
    "thumbnails",
    "channelTitle",
    "liveBroadcastContent",
)


def _api_error(reason: str, status: int) -> YviError:
    return map_api_error(status, {"error": {"code": status, "errors": [{"reason": reason}]}})


def _etag(resource: JsonObject) -> str:
    body = json.dumps(resource, sort_keys=True).encode("utf-8")
    return f'"{hashlib.sha256(body).hexdigest()[:16]}"'


def _timestamp(value: str) -> datetime:
    try:
        timestamp = datetime.fromisoformat(value)
    except ValueError:
        raise _api_error("invalidParameter", 400) from None
    if timestamp.tzinfo is None:
        raise _api_error("invalidParameter", 400)
    return timestamp


def _by_ids(index: dict[str, JsonObject], ids: Iterable[str]) -> list[JsonObject]:
    return [index[key] for key in dict.fromkeys(ids) if key in index]


def _privacy(resource: JsonObject) -> str:
    return resource.get("status", {}).get("privacyStatus", "public")


def _duration_matches(video: JsonObject, requested: str) -> bool:
    if requested == "any":
        return True
    seconds = parse_iso8601_duration(video.get("contentDetails", {}).get("duration"))
    if not seconds:
        return False
    if seconds < 240:
        return requested == "short"
    if seconds <= 1200:
        return requested == "medium"
    return requested == "long"


def _relevance(query: list[str], snippet: JsonObject, tags: list[str]) -> int:
    title = Counter(tokenize(snippet.get("title", "")))
    labels = Counter(tokenize(" ".join(tags)))
    description = Counter(tokenize(snippet.get("description", "")))
    return sum(3 * title[term] + 2 * labels[term] + description[term] for term in query)


def _search_hit(resource: JsonObject, kind: str) -> JsonObject:
    source = resource["snippet"]
    snippet = {key: source[key] for key in _SEARCH_SNIPPET_FIELDS if key in source}
    if kind == "channel":
        snippet.update(channelId=resource["id"], channelTitle=source["title"])
    return {
        "kind": "youtube#searchResult",
        "id": {"kind": f"youtube#{kind}", f"{kind}Id": resource["id"]},
        "snippet": snippet,
    }


def _next_id(prefix: str, numbers: Iterator[int], taken: Iterable[str]) -> str:
    for number in numbers:
        identifier = f"{prefix}{number:06d}"
        if identifier not in taken:
            return identifier
    raise AssertionError("Fixture ID counter exhausted")  # pragma: no cover


class FixtureTransport:
    """Replay API-shaped fixture responses with independent state for each instance."""

    def __init__(self, corpus: dict | None = None, fail: dict | None = None, profile: str = "default"):
        if corpus is None:
            corpus = json.loads(files("yvi_mcp").joinpath("data", "corpus.json").read_text(encoding="utf-8"))
        else:
            corpus = deepcopy(corpus)
        self._videos = corpus.get("videos", {})
        self._channels = corpus.get("channels", {})
        self._categories = corpus.get("categories", {})
        self._playlists = corpus.get("playlists", {})
        self._playlist_items = corpus.get("playlist_items", {})
        profiles = corpus.get("me", {})
        if profile not in profiles and profile not in {"default", "empty", "nochannel"}:
            raise ValueError("Unknown fixture profile")
        self._profile = profiles.get(profile, {})
        self._playlist_numbers = count(1)
        self._item_numbers = count(1)
        self._item_ids = {item["id"] for items in self._playlist_items.values() for item in items}
        self._page_offsets: OrderedDict[PageKey, dict[str, int]] = OrderedDict()
        self._lock = Lock()

    def send(self, call: ApiCall) -> dict:
        """Execute one simulated request and return a caller-owned JSON resource or page."""
        list_methods = {
            "videos.list": self._list_videos,
            "channels.list": self._list_channels,
            "playlists.list": self._list_playlists,
            "playlistItems.list": self._list_playlist_items,
            "subscriptions.list": self._list_subscriptions,
            "videoCategories.list": self._list_categories,
            "search.list": self._search,
        }
        with self._lock:
            if call.api_method in list_methods:
                result = self._page(call, list_methods[call.api_method](call.params))
            elif call.api_method == "playlists.insert":
                result = self._insert_playlist(call.body or {})
            elif call.api_method == "playlistItems.insert":
                result = self._insert_item(call.body or {})
            else:
                raise _api_error("invalidParameter", 400)
            return deepcopy(result)

    def _page(self, call: ApiCall, resources: list[JsonObject]) -> JsonObject:
        params = call.params
        default_limit = "5" if call.api_method == "search.list" else "50"
        try:
            limit = int(params.get("maxResults", default_limit))
        except ValueError:
            raise _api_error("invalidParameter", 400) from None
        if not 0 <= limit <= 50:
            raise _api_error("invalidParameter", 400)

        key = (
            call.api_method,
            tuple(sorted((k, v) for k, v in params.items() if k not in {"maxResults", "pageToken"})),
        )
        offsets = self._page_offsets.setdefault(key, {})
        self._page_offsets.move_to_end(key)
        if len(self._page_offsets) > 256:
            self._page_offsets.popitem(last=False)

        page, start = 1, 0
        if token := params.get("pageToken"):
            match = _PAGE_TOKEN.fullmatch(token)
            if match is None or match[1] == "1":
                raise _api_error("invalidPageToken", 400)
            page = int(match[1])
            start = int(match[2]) if match[2] else offsets.get(token, (page - 1) * limit)
        end = start + limit
        items = resources[start:end]
        response = {
            "kind": _LIST_KINDS[call.api_method],
            "items": items,
            "pageInfo": {"totalResults": len(resources), "resultsPerPage": len(items)},
        }
        if items and end < len(resources):
            next_page = f"P{page + 1}"
            # Preserve the issued offset when a caller changes maxResults on the final page.
            # Use a disambiguating offset if two page sizes share the same query and page number.
            response["nextPageToken"] = (
                next_page if offsets.setdefault(next_page, end) == end else f"{next_page}_{end}"
            )
        response["etag"] = _etag(response)
        return response

    def _list_videos(self, params: dict[str, str]) -> list[JsonObject]:
        ids = (
            self._profile.get("liked_video_ids", [])
            if params.get("myRating") == "like"
            else params.get("id", "").split(",")
        )
        return [video for video in _by_ids(self._videos, ids) if _privacy(video) != "private"]

    def _list_channels(self, params: dict[str, str]) -> list[JsonObject]:
        if params.get("mine") == "true":
            return _by_ids(self._channels, [self._profile.get("channel_id")])
        handle = params.get("forHandle")
        username = params.get("forUsername")
        if handle or username:
            wanted = (handle or username).removeprefix("@").casefold()
            for channel in self._channels.values():
                custom_url = channel["snippet"].get("customUrl", "")
                if handle and not custom_url.startswith("@"):
                    continue
                slug = custom_url.rstrip("/").rsplit("/", 1)[-1].removeprefix("@")
                if wanted and slug.casefold() == wanted:
                    return [channel]
            return []
        return _by_ids(self._channels, params.get("id", "").split(","))

    def _list_playlists(self, params: dict[str, str]) -> list[JsonObject]:
        if params.get("mine") == "true":
            return _by_ids(self._playlists, self._profile.get("playlist_ids", []))
        return _by_ids(self._playlists, params.get("id", "").split(","))

    def _list_playlist_items(self, params: dict[str, str]) -> list[JsonObject]:
        playlist_id = params.get("playlistId", "")
        if playlist_id not in self._playlists:
            raise _api_error("playlistNotFound", 404)
        return self._playlist_items.get(playlist_id, [])

    def _list_subscriptions(self, params: dict[str, str]) -> list[JsonObject]:
        return self._profile.get("subscriptions", []) if params.get("mine") == "true" else []

    def _list_categories(self, params: dict[str, str]) -> list[JsonObject]:
        if ids := params.get("id"):
            return _by_ids(self._categories, ids.split(","))
        return list(self._categories.values())

    def _search(self, params: dict[str, str]) -> list[JsonObject]:
        kind = params.get("type", "video")
        if kind not in {"video", "channel"}:
            raise _api_error("invalidParameter", 400)
        duration = params.get("videoDuration", "any")
        if duration not in {"any", "short", "medium", "long"}:
            raise _api_error("invalidParameter", 400)
        after = _timestamp(params["publishedAfter"]) if params.get("publishedAfter") else None
        language = normalise_language(params.get("relevanceLanguage"))
        channel_id = params.get("channelId")
        query = tokenize(params.get("q", ""))

        scored = []
        resources = self._videos if kind == "video" else self._channels
        for key, resource in resources.items():
            snippet = resource["snippet"]
            if channel_id and snippet.get("channelId", key) != channel_id:
                continue
            if after is not None and (
                not snippet.get("publishedAt") or _timestamp(snippet["publishedAt"]) < after
            ):
                continue
            if kind == "video":
                if _privacy(resource) != "public" or not _duration_matches(resource, duration):
                    continue
                tags = snippet.get("tags") or []
            else:
                keywords = resource.get("brandingSettings", {}).get("channel", {}).get("keywords", "")
                tags = [keywords or ""]
            score = _relevance(query, snippet, tags)
            if query and not score:
                continue
            resource_language = normalise_language(snippet.get("defaultAudioLanguage")) or normalise_language(
                snippet.get("defaultLanguage")
            )
            # Scale both paths by five to apply the 1.2 boost without floating-point tie differences.
            weight = 6 if kind == "video" and language and resource_language == language else 5
            scored.append((score * weight, key))
        scored.sort(key=lambda item: (-item[0], item[1]))
        return [_search_hit(resources[key], kind) for _, key in scored]

    def _require_channel(self) -> JsonObject:
        channel = self._channels.get(self._profile.get("channel_id"))
        if channel is None:
            raise _api_error("youtubeSignupRequired", 403)
        return channel

    def _insert_playlist(self, body: JsonObject) -> JsonObject:
        channel = self._require_channel()
        snippet = body.get("snippet")
        status = body.get("status", {})
        if not isinstance(snippet, dict) or not isinstance(status, dict):
            raise _api_error("invalidParameter", 400)
        title = snippet.get("title")
        description = snippet.get("description", "")
        privacy_status = status.get("privacyStatus", "private")
        if not isinstance(title, str) or not title.strip() or not isinstance(description, str):
            raise _api_error("invalidParameter", 400)
        if privacy_status not in ("private", "public", "unlisted"):
            raise _api_error("invalidParameter", 400)

        playlist_id = _next_id("PLFIX", self._playlist_numbers, self._playlists)
        playlist = {
            "kind": "youtube#playlist",
            "id": playlist_id,
            "snippet": {
                "publishedAt": _INSERTED_AT,
                "channelId": channel["id"],
                "channelTitle": channel["snippet"]["title"],
                "title": title,
                "description": description,
            },
            "contentDetails": {"itemCount": 0},
            "status": {"privacyStatus": privacy_status},
        }
        playlist["etag"] = _etag(playlist)
        self._playlists[playlist_id] = playlist
        self._playlist_items[playlist_id] = []
        self._profile.setdefault("playlist_ids", []).insert(0, playlist_id)
        return playlist

    def _insert_item(self, body: JsonObject) -> JsonObject:
        channel = self._require_channel()
        snippet = body.get("snippet")
        if not isinstance(snippet, dict) or not isinstance(snippet.get("resourceId"), dict):
            raise _api_error("invalidParameter", 400)
        playlist_id = snippet.get("playlistId")
        video_id = snippet["resourceId"].get("videoId")
        if not isinstance(playlist_id, str) or not isinstance(video_id, str):
            raise _api_error("invalidParameter", 400)
        playlist = self._playlists.get(playlist_id)
        if playlist is None:
            raise _api_error("playlistNotFound", 404)
        if playlist_id not in self._profile.get("playlist_ids", []):
            raise _api_error("forbidden", 403)
        video = self._videos.get(video_id)
        if video is None or _privacy(video) == "private":
            raise _api_error("videoNotFound", 404)

        items = self._playlist_items.get(playlist_id, [])
        position = snippet.get("position", len(items))
        if not isinstance(position, int) or isinstance(position, bool) or not 0 <= position <= len(items):
            raise _api_error("invalidParameter", 400)
        item_id = _next_id("PIFIX", self._item_numbers, self._item_ids)
        resource = video["snippet"]
        item = {
            "kind": "youtube#playlistItem",
            "id": item_id,
            "snippet": {
                "publishedAt": _INSERTED_AT,
                "channelId": channel["id"],
                "channelTitle": channel["snippet"]["title"],
                "title": resource["title"],
                "description": resource.get("description", ""),
                "playlistId": playlist_id,
                "position": position,
                "resourceId": {"kind": "youtube#video", "videoId": video_id},
                "videoOwnerChannelId": resource["channelId"],
                "videoOwnerChannelTitle": resource.get("channelTitle", ""),
            },
            "contentDetails": {"videoId": video_id, "videoPublishedAt": resource["publishedAt"]},
            "status": {"privacyStatus": _privacy(video)},
        }
        items.insert(position, item)
        self._playlist_items[playlist_id] = items
        self._item_ids.add(item_id)
        for index in range(position, len(items)):
            current = items[index]
            current["snippet"]["position"] = index
            current.pop("etag", None)
            current["etag"] = _etag(current)
        playlist["contentDetails"]["itemCount"] = len(items)
        playlist.pop("etag", None)
        playlist["etag"] = _etag(playlist)
        return item
