"""Personalized video recommendations from the signed-in user's activity (FR-3)."""

# Owner: SS, Day 6

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from yvi_mcp.errors import ErrorCode, YviError
from yvi_mcp.models import CHANNEL_ID_RE
from yvi_mcp.parsing.chapters import parse_chapters
from yvi_mcp.server.schemas import RankedVideo, RecommendationsResult
from yvi_mcp.services.lookup import to_video_view
from yvi_mcp.services.similar_videos import _language_code, _view_context
from yvi_mcp.services.text import TfidfIndex, cosine, tokenize, top_terms, video_document

if TYPE_CHECKING:
    from yvi_mcp.models import Subscription, Video
    from yvi_mcp.server.context import AppContext

_SOURCES = ("likes", "subscriptions", "playlists")
_SEARCH_LIMIT = 50
_UPLOAD_CHANNELS = 5
_UPLOAD_LIMIT = 10
_PER_CHANNEL = 2
_MIN_PROFILE_ITEMS = 5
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


def _candidate_ids(ctx: AppContext, profile: _Profile, topic_focus: str, language: str | None) -> list[str]:
    terms = top_terms(_profile_vector(profile.signals), 9)
    queries = [" ".join(terms[start : start + 3]) for start in range(0, 9, 3)]
    if topic_focus:
        queries = [f"{query} {topic_focus}".strip() for query in queries]
    hits = []
    for query in dict.fromkeys(filter(None, queries)):
        results = ctx.provider.search(
            query, kind="video", max_results=_SEARCH_LIMIT, relevance_language=language
        )
        hits.extend(hit.id for hit in results[:_SEARCH_LIMIT])

    oldest = datetime.min.replace(tzinfo=UTC)
    recent = sorted(
        profile.subscriptions,
        key=lambda sub: _utc(sub.subscribed_at) if sub.subscribed_at else oldest,
        reverse=True,
    )
    channel_ids = dict.fromkeys(
        sub.channel_id for sub in recent if re.fullmatch(CHANNEL_ID_RE, sub.channel_id)
    )
    for channel_id in list(channel_ids)[:_UPLOAD_CHANNELS]:
        uploads = _profile_read(
            lambda channel_id=channel_id: ctx.provider.playlist_items(f"UU{channel_id[2:]}", _UPLOAD_LIMIT),
            profile,
            "Some recent uploads from your subscriptions could not be loaded.",
        )
        hits.extend(item.video_id for item in uploads[:_UPLOAD_LIMIT])
    return [video_id for video_id in dict.fromkeys(hits) if video_id not in profile.excluded_ids]


def _eligible(video: Video, max_seconds: float | None, language: str | None) -> bool:
    return (
        video.privacy_status == "public"
        and video.embeddable
        and video.live_broadcast_content == "none"
        and (max_seconds is None or (video.duration_s is not None and video.duration_s <= max_seconds))
        and (language is None or video.language == language)
    )


@dataclass(frozen=True)
class _ScoredVideo:
    video: Video
    score: float
    vector: dict[str, float]


def _diversify(scored: list[_ScoredVideo], max_results: int) -> list[_ScoredVideo]:
    selected = []
    channels: Counter[str] = Counter()
    for item in scored:
        channel_id = item.video.channel_id
        if channels[channel_id] < _PER_CHANNEL:
            selected.append(item)
            channels[channel_id] += 1
            if len(selected) == max_results:
                break

    categories = {item.video.category_id for item in selected if item.video.category_id}
    if len(selected) < 2 or len(categories) != 1:
        return selected

    category_count = sum(item.video.category_id in categories for item in selected)
    threshold = 0.5 * selected[0].score
    for index in range(len(selected) - 1, 0, -1):
        removed = selected[index].video
        if category_count == 1 and removed.category_id in categories:
            continue
        for item in scored:
            video = item.video
            if item.score < threshold:
                break
            if not video.category_id or video.category_id in categories:
                continue
            remaining = channels[video.channel_id] - int(removed.channel_id == video.channel_id)
            if remaining < _PER_CHANNEL:
                selected[index] = item
                return sorted(selected, key=lambda item: (-item.score, item.video.id))
    return selected


def _reasons(
    item: _ScoredVideo,
    signals: list[_Signal],
    signal_vectors: list[dict[str, float]],
    subscribed: dict[str, str],
) -> list[str]:
    best: dict[str, tuple[float, str]] = {}
    category_like: _Signal | None = None
    for signal, vector in zip(signals, signal_vectors, strict=True):
        if signal.weight <= 0:
            continue
        similarity = cosine(item.vector, vector)
        if similarity > best.get(signal.source, (0.0, ""))[0]:
            best[signal.source] = (similarity, signal.label)
        if signal.category_id and signal.category_id == item.video.category_id:
            if category_like is None or signal.weight > category_like.weight:
                category_like = signal

    reasons = []
    if liked := best.get("likes"):
        reasons.append(f"similar to '{liked[1]}' you liked")
    elif category_like is not None:
        reasons.append(f"in the same category as '{category_like.label}' you liked")
    if channel := subscribed.get(item.video.channel_id):
        reasons.append(f"from {channel}, which you subscribe to")
    elif subscription := best.get("subscriptions"):
        reasons.append(f"matches your subscription to '{subscription[1]}'")
    if playlist := best.get("playlists"):
        reasons.append(f"matches your playlist '{playlist[1]}'")
    return reasons


def _rank(ctx: AppContext, profile: _Profile, candidates: list[Video], max_results: int) -> list[RankedVideo]:
    profile_docs = [signal.tokens for signal in profile.signals]
    candidate_docs = [_video_tokens(video) for video in candidates]
    index = TfidfIndex.fit([*profile_docs, *candidate_docs])
    vectors = [index.vector(doc) for doc in profile_docs]
    interest = _interest_vector(profile.signals, vectors)
    categories = _categories(profile.signals)
    subscribed = {sub.channel_id: sub.title or sub.channel_id for sub in profile.subscriptions}
    weights = ctx.weights["recommend"]
    scored = []
    for video, doc in zip(candidates, candidate_docs, strict=True):
        vector = index.vector(doc)
        affinity = categories.get(video.category_id or "", 0.0)
        score = weights["profile_cos"] * cosine(vector, interest) + weights["category_affinity"] * affinity
        if score > 0 or video.channel_id in subscribed:
            scored.append(_ScoredVideo(video, min(score, 1.0), vector))
    scored.sort(key=lambda item: (-item.score, item.video.id))
    selected = _diversify(scored, max_results)
    if not selected:
        return []
    view_ctx = _view_context(ctx, selected[0].video, (item.video for item in selected[1:]))
    return [
        RankedVideo(
            rank=rank,
            video=to_video_view(view_ctx, item.video),
            score=item.score,
            reasons=_reasons(item, profile.signals, vectors, subscribed),
        )
        for rank, item in enumerate(selected, 1)
    ]


def recommend_videos(
    ctx: AppContext,
    max_results: int = 10,
    topic_focus: str | None = None,
    max_duration_minutes: float | None = None,
    language: str | None = None,
    include_sources: tuple[str, ...] = _SOURCES,
) -> RecommendationsResult:
    """Return explainable recommendations within the FR-3 search and quota limits."""
    if type(max_results) is not int or not 1 <= max_results <= 50:
        raise YviError(
            ErrorCode.INVALID_INPUT, "max_results must be between 1 and 50", hint="Ask for 1 to 50 results."
        )
    if max_duration_minutes is not None and (
        not math.isfinite(max_duration_minutes) or max_duration_minutes <= 0
    ):
        raise YviError(
            ErrorCode.INVALID_INPUT,
            "max_duration_minutes must be positive and finite",
            hint="Give a positive duration in minutes.",
        )
    sources = set(include_sources)
    if not sources.issubset(_SOURCES):
        raise YviError(
            ErrorCode.INVALID_INPUT,
            "include_sources must contain only likes, subscriptions or playlists",
            hint="Choose any of likes, subscriptions and playlists.",
        )
    language_code = _language_code(language)
    ctx.token_manager.access_token("read")
    profile = _load_profile(ctx, sources)
    if len(profile.signals) < _MIN_PROFILE_ITEMS:
        return RecommendationsResult(
            cold_start=True,
            profile_counts=profile.counts,
            summary="Add more activity on YouTube or try search_videos with a topic to get started.",
            warnings=profile.warnings,
        )
    ids = _candidate_ids(ctx, profile, (topic_focus or "").strip(), language_code)
    max_seconds = None if max_duration_minutes is None else max_duration_minutes * 60
    candidates = (
        [video for video in ctx.provider.videos(ids) if _eligible(video, max_seconds, language_code)]
        if ids
        else []
    )
    items = _rank(ctx, profile, candidates, max_results)
    if len(items) < max_results:
        profile.warnings.append(f"Only {len(items)} of {max_results} requested results qualified.")
    return RecommendationsResult(items=items, profile_counts=profile.counts, warnings=profile.warnings)
