"""Find and explain similar videos over the provider interface (FR-1)."""

# Owner: SS, Day 4

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import replace
from datetime import UTC, date, datetime
from typing import TYPE_CHECKING

from yvi_mcp.errors import ErrorCode, YviError
from yvi_mcp.models import CHANNEL_ID_RE, Video
from yvi_mcp.parsing.chapters import parse_chapters
from yvi_mcp.parsing.languages import normalize_language
from yvi_mcp.server.schemas import RankedVideo, SimilarVideosResult
from yvi_mcp.services import lookup
from yvi_mcp.services.similarity import reasons_for_video, score_video
from yvi_mcp.services.text import TfidfIndex, tokenize, top_terms, video_document

if TYPE_CHECKING:
    from yvi_mcp.server.context import AppContext

_SEARCH_LIMITS = (50, 50, 40)
_RECENT_UPLOADS = 10  # FR-1.2 limits search results plus uploads to 150 candidates.
_PER_CHANNEL = 3
_SEED_HINT = "Paste a link or ID for an available YouTube video."
_LANGUAGE_TAG = re.compile(r"[a-z]{2}(?:[-_][a-z0-9]+)*")


def _language_code(language: str | None) -> str | None:
    if language is None:
        return None
    if code := normalize_language(language):
        return code
    tag = language.strip().lower()
    if _LANGUAGE_TAG.fullmatch(tag):
        return tag[:2]
    raise YviError(
        ErrorCode.INVALID_INPUT,
        "language must be a language name or a two-letter language code",
        hint="Use a language such as English or hi.",
    )


def _with_timezone(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


def _seed_video(ctx: AppContext, video_ref: str) -> Video:
    resolved = lookup.resolve(ctx, video_ref, expect="video")
    found = ctx.provider.videos([resolved.id]) if resolved.id else []
    if not found:
        raise YviError(ErrorCode.NOT_FOUND, "Video not found, private or deleted", hint=_SEED_HINT)
    seed = found[0]
    if seed.privacy_status not in {"public", "unlisted"} or not seed.embeddable:
        raise YviError(ErrorCode.UNAVAILABLE, "The seed video is unavailable", hint=_SEED_HINT)
    return seed


def _document(video: Video) -> list[str]:
    return video_document(video, parse_chapters(video.description))


def _recent_upload_ids(ctx: AppContext, channel_id: str) -> list[str]:
    if not re.fullmatch(CHANNEL_ID_RE, channel_id):
        return []
    try:
        uploads = ctx.provider.playlist_items(f"UU{channel_id[2:]}", _RECENT_UPLOADS)
    except YviError as exc:
        if exc.code in {ErrorCode.NOT_FOUND, ErrorCode.UNAVAILABLE}:
            return []  # Search results still work if the optional uploads playlist is unavailable.
        raise
    return [item.video_id for item in uploads[:_RECENT_UPLOADS]]


def _candidate_ids(
    ctx: AppContext,
    seed: Video,
    seed_doc: list[str],
    excluded_channels: set[str],
    language: str | None,
    after: datetime | None,
) -> list[str]:
    seed_index = TfidfIndex.fit([seed_doc])
    terms = top_terms(seed_index.vector(seed_doc), 6)
    queries = (" ".join(terms[:3]), " ".join(terms[3:]), " ".join(tokenize(seed.title)[:8]))
    hits = []
    seen_queries = set()
    for query, limit in zip(queries, _SEARCH_LIMITS, strict=True):
        if not query or query in seen_queries:
            continue
        seen_queries.add(query)
        results = ctx.provider.search(
            query, kind="video", max_results=limit, relevance_language=language, published_after=after
        )
        hits.extend(hit.id for hit in results[:limit])
    if seed.channel_id not in excluded_channels:
        hits.extend(_recent_upload_ids(ctx, seed.channel_id))
    return [video_id for video_id in dict.fromkeys(hits) if video_id != seed.id]


def _view_context(ctx: AppContext, seed: Video, candidates: Iterable[Video]) -> AppContext:
    if ctx.categories is None:
        category_id = seed.category_id or next(
            (video.category_id for video in candidates if video.category_id), None
        )
        if category_id is not None:
            ctx.category_name(category_id)
            if ctx.categories is None:
                # One failed category lookup must not turn a ranked list into repeated quota charges.
                return replace(ctx, categories={})
    return ctx


def _ranked_videos(
    ctx: AppContext,
    seed: Video,
    seed_doc: list[str],
    candidates: list[Video],
    max_results: int,
) -> list[RankedVideo]:
    if not candidates:
        return []
    docs = [_document(candidate) for candidate in candidates]
    index = TfidfIndex.fit([seed_doc, *docs])
    seed_vec = index.vector(seed_doc)
    weights = ctx.weights["video"]
    scored = []
    for video, doc in zip(candidates, docs, strict=True):
        vector = index.vector(doc)
        score, contributions = score_video(seed_vec, vector, seed, video, weights)
        scored.append((score, video, vector, contributions))
    scored.sort(key=lambda item: (-item[0], item[1].id))

    ranked = []
    channels: Counter[str] = Counter()
    for score, video, vector, contributions in scored:
        if channels[video.channel_id] >= _PER_CHANNEL:
            continue
        channels[video.channel_id] += 1
        view = lookup.to_video_view(ctx, video)
        reasons = reasons_for_video(seed_vec, vector, seed, video, contributions, view.category_name)
        ranked.append(RankedVideo(rank=len(ranked) + 1, video=view, score=score, reasons=reasons))
        if len(ranked) == max_results:
            break
    return ranked


def find_similar_videos(
    ctx: AppContext,
    video_ref: str,
    max_results: int = 10,
    max_duration_minutes: float | None = None,
    language: str | None = None,
    published_after: datetime | date | str | None = None,
    exclude_channel_ids: Iterable[str] = (),
    same_channel_allowed: bool = True,
) -> SimilarVideosResult:
    """Resolve a video, gather bounded candidates, and return explained similarity rankings."""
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
    language_code = _language_code(language)
    after = lookup._as_datetime(published_after)
    if after is not None:
        after = _with_timezone(after)

    seed = _seed_video(ctx, video_ref)
    excluded_channels = set(exclude_channel_ids)
    if not same_channel_allowed:
        excluded_channels.add(seed.channel_id)
    seed_doc = _document(seed)
    ids = _candidate_ids(ctx, seed, seed_doc, excluded_channels, language_code, after)
    max_s = None if max_duration_minutes is None else max_duration_minutes * 60
    candidates = []
    if ids:
        for video in ctx.provider.videos(ids):
            if (
                video.channel_id in excluded_channels
                or video.privacy_status != "public"
                or not video.embeddable
            ):
                continue
            if video.live_broadcast_content != "none":
                continue
            if max_s is not None and (video.duration_s is None or video.duration_s > max_s):
                continue
            if language_code is not None and video.language != language_code:
                continue
            if after is not None and _with_timezone(video.published_at) < after:
                continue
            candidates.append(video)

    view_ctx = _view_context(ctx, seed, candidates)
    ranked = _ranked_videos(view_ctx, seed, seed_doc, candidates, max_results)
    limited = not seed.tags or not seed.description.strip()
    warnings = []
    if limited:
        warnings.append("Limited seed metadata: tags or description are missing.")
    if len(ranked) < max_results:
        warnings.append(f"Only {len(ranked)} of {max_results} requested results qualified.")
    return SimilarVideosResult(
        seed=lookup.to_video_view(view_ctx, seed),
        items=ranked,
        limited_metadata=limited,
        candidates_considered=len(ids),
        warnings=warnings,
    )
