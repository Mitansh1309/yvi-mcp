"""Personalized video recommendations from the signed-in user's activity (FR-3)."""

# Owner: SS, Day 6

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from yvi_mcp.errors import ErrorCode, YviError
from yvi_mcp.parsing.chapters import parse_chapters
from yvi_mcp.services.text import TfidfIndex, tokenize, video_document

if TYPE_CHECKING:
    from yvi_mcp.models import Subscription, Video
    from yvi_mcp.server.context import AppContext

_SOURCES = ("likes", "subscriptions", "playlists")
_RECOVERABLE_PROFILE_ERRORS = {
    ErrorCode.NOT_FOUND,
    ErrorCode.UNAVAILABLE,
    ErrorCode.CHANNEL_REQUIRED,
    ErrorCode.RATE_LIMITED,
    ErrorCode.UPSTREAM_ERROR,
}


@dataclass(frozen=True)
class _Signal:
    source: str
    label: str
    tokens: list[str]
    weight: float
    category_id: str | None = None


@dataclass
class _Profile:
    signals: list[_Signal] = field(default_factory=list)
    subscriptions: list[Subscription] = field(default_factory=list)
    excluded_ids: set[str] = field(default_factory=set)
    counts: dict[str, int] = field(default_factory=lambda: dict.fromkeys((*_SOURCES, "playlist_items"), 0))
    warnings: list[str] = field(default_factory=list)


def _video_tokens(video: Video) -> list[str]:
    return video_document(video, parse_chapters(video.description))


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _decay(age: float, half_life: float) -> float:
    return 0.5 ** (max(0.0, age) / half_life) if half_life > 0 else 1.0


def _age_days(now: datetime, date: datetime | None) -> float:
    return (_utc(now) - _utc(date)).total_seconds() / 86400 if date is not None else 0.0


def _profile_read[T](
    read: Callable[[], list[T]],
    profile: _Profile,
    warning: str,
    *,
    playlist_items: bool = False,
) -> list[T]:
    try:
        return read()
    except YviError as exc:
        recoverable = exc.code in _RECOVERABLE_PROFILE_ERRORS
        inaccessible_playlist = playlist_items and exc.code == ErrorCode.INSUFFICIENT_SCOPE
        if not (recoverable or inaccessible_playlist):
            raise
        if warning not in profile.warnings:
            profile.warnings.append(warning)
        return []


def _cap(weights: dict, key: str, ceiling: int) -> int:
    return max(0, min(int(weights.get(key, ceiling)), ceiling))


def _load_profile(ctx: AppContext, sources: set[str]) -> _Profile:
    profile = _Profile()
    weights = ctx.weights["recommend"]
    now = ctx.clock.now()
    half_life_days = weights["half_life_days"]

    if "likes" in sources:
        limit = _cap(weights, "max_likes", 200)
        liked = _profile_read(
            lambda: ctx.provider.liked_videos(limit), profile, "Liked videos could not be loaded."
        )
        profile.counts["likes"] = len(liked)
        for position, video in enumerate(liked):
            profile.excluded_ids.add(video.id)
            weight = weights["likes"] * _decay(position, weights["likes_position_half"])
            profile.signals.append(
                _Signal("likes", video.title or video.id, _video_tokens(video), weight, video.category_id)
            )

    if "subscriptions" in sources:
        limit = _cap(weights, "max_subscriptions", 200)
        profile.subscriptions = _profile_read(
            lambda: ctx.provider.my_subscriptions(limit), profile, "Subscriptions could not be loaded."
        )
        profile.counts["subscriptions"] = len(profile.subscriptions)
        for sub in profile.subscriptions:
            weight = weights["subscriptions"] * _decay(_age_days(now, sub.subscribed_at), half_life_days)
            tokens = tokenize(f"{sub.title} {sub.description}")
            profile.signals.append(_Signal("subscriptions", sub.title or sub.channel_id, tokens, weight))

    if "playlists" in sources:
        limit = _cap(weights, "max_playlists", 20)
        playlists = _profile_read(
            lambda: ctx.provider.my_playlists(limit), profile, "Your playlists could not be loaded."
        )
        profile.counts["playlists"] = len(playlists)
        item_limit = _cap(weights, "max_playlist_items", 50)
        for playlist in playlists:
            items = _profile_read(
                lambda playlist_id=playlist.id: ctx.provider.playlist_items(playlist_id, item_limit),
                profile,
                "Some saved playlist items could not be loaded.",
                playlist_items=True,
            )
            profile.counts["playlist_items"] += len(items)
            for item in items:
                profile.excluded_ids.add(item.video_id)
                weight = weights["playlist_items"] * _decay(_age_days(now, item.added_at), half_life_days)
                tokens = tokenize(f"{item.title} {item.description}")
                profile.signals.append(_Signal("playlists", playlist.title or playlist.id, tokens, weight))
    return profile


def _interest_vector(signals: list[_Signal], vectors: list[dict[str, float]]) -> dict[str, float]:
    totals: Counter[str] = Counter()
    for signal, vector in zip(signals, vectors, strict=True):
        totals.update({term: signal.weight * value for term, value in vector.items()})
    norm = math.sqrt(math.fsum(weight * weight for weight in totals.values()))
    return {term: weight / norm for term, weight in totals.items()} if norm else {}


def _categories(signals: list[_Signal]) -> dict[str, float]:
    weights: Counter[str] = Counter()
    for signal in signals:
        if signal.category_id:
            weights[signal.category_id] += signal.weight
    total = weights.total()
    return {category: weight / total for category, weight in weights.items()} if total else {}


def _profile_vector(signals: list[_Signal]) -> dict[str, float]:
    index = TfidfIndex.fit([signal.tokens for signal in signals])
    return _interest_vector(signals, [index.vector(signal.tokens) for signal in signals])
