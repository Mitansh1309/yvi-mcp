"""Find similar channels from metadata and recent uploads (FR-2)."""

# Owner: SS, Day 5

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, timedelta
from typing import TYPE_CHECKING

from yvi_mcp.errors import ErrorCode, YviError
from yvi_mcp.models import Channel, Video
from yvi_mcp.parsing.durations import format_hms
from yvi_mcp.server.schemas import ChannelView, RankedChannel, SimilarChannelsResult
from yvi_mcp.services import lookup
from yvi_mcp.services.similarity import (
    ChannelProfile,
    category_distribution,
    median_duration,
    score_channel,
    shared_terms,
    topic_jaccard,
)
from yvi_mcp.services.text import TfidfIndex, channel_document, cosine, top_terms

if TYPE_CHECKING:
    from yvi_mcp.server.context import AppContext

_PROFILE_UPLOADS = 25
_SHORTLIST_SIZE = 20
_UPLOAD_RATE_WINDOW = timedelta(days=30)


def _recent_uploads(ctx: AppContext, channel: Channel) -> list[Video]:
    # A channel that reports 0 videos has nothing to profile; YouTube answers 404 for its uploads playlist,
    # and errors are not cached, so asking would cost a unit and a round trip on every call (NFR-PERF-2).
    if not channel.uploads_playlist_id or channel.video_count == 0:
        return []
    try:
        items = ctx.provider.playlist_items(channel.uploads_playlist_id, _PROFILE_UPLOADS)
    except YviError as exc:
        if exc.code in {ErrorCode.NOT_FOUND, ErrorCode.UNAVAILABLE}:
            return []  # A missing uploads playlist still allows a metadata-only profile.
        raise
    ids = list(dict.fromkeys(item.video_id for item in items[:_PROFILE_UPLOADS]))
    if not ids:
        return []
    return [
        video
        for video in ctx.provider.videos(ids)
        if video.channel_id == channel.id
        and video.privacy_status == "public"
        and video.live_broadcast_content == "none"
    ]


def _uploads_per_30_days(uploads: list[Video]) -> float | None:
    if not uploads:
        return None
    dates = [
        video.published_at.replace(tzinfo=UTC) if video.published_at.tzinfo is None else video.published_at
        for video in uploads
    ]
    span = max(max(dates) - min(dates), _UPLOAD_RATE_WINDOW)
    return len(uploads) * (_UPLOAD_RATE_WINDOW / span)


def _profile(ctx: AppContext, channel: Channel) -> ChannelProfile:
    uploads = _recent_uploads(ctx, channel)
    return ChannelProfile(
        channel=channel,
        document=channel_document(channel, uploads),
        categories=category_distribution(uploads),
        median_duration_s=median_duration(uploads),
        uploads_per_30_days=_uploads_per_30_days(uploads),
    )


def _candidates(ctx: AppContext, seed: ChannelProfile, search_budget: int) -> list[Channel]:
    index = TfidfIndex.fit([seed.document])
    terms = top_terms(index.vector(seed.document), 6)
    head, tail = " ".join(terms[:3]), " ".join(terms[3:])
    searches = (("channel", head, 25), ("video", head, 50), ("video", tail, 50))

    ids = set()
    for kind, query, limit in searches[:search_budget]:
        if not query:
            continue
        hits = ctx.provider.search(query, kind=kind, max_results=limit)
        ids.update(hit.id if kind == "channel" else hit.channel_id for hit in hits[:limit])
    ids.discard(seed.channel.id)
    ids.discard("")
    return ctx.provider.channels(sorted(ids)) if ids else []


def _shortlist(seed: Channel, candidates: list[Channel], weights: Mapping[str, float]) -> list[Channel]:
    seed_doc = channel_document(seed)
    docs = [channel_document(channel) for channel in candidates]
    index = TfidfIndex.fit([seed_doc, *docs])
    seed_vec = index.vector(seed_doc)
    scored = [
        (
            weights["text_cos"] * cosine(seed_vec, index.vector(doc))
            + weights["topic_jaccard"] * topic_jaccard(seed.topic_categories, channel.topic_categories),
            channel,
        )
        for channel, doc in zip(candidates, docs, strict=True)
    ]
    scored.sort(key=lambda row: (-row[0], row[1].id))
    return [channel for _, channel in scored[:_SHORTLIST_SIZE]]


def _reasons(
    seed: ChannelProfile,
    candidate: ChannelProfile,
    seed_vec: dict[str, float],
    cand_vec: dict[str, float],
    contributions: Mapping[str, float],
) -> list[str]:
    terms = shared_terms(seed_vec, cand_vec)
    messages = {
        "text_cos": f"shares terms: {', '.join(terms)}" if terms else "",
        "topic_jaccard": "shared topic categories",
        "category_distribution_cos": "similar category mix",
    }
    if seed.median_duration_s is not None and candidate.median_duration_s is not None:
        seed_duration = format_hms(int(seed.median_duration_s))
        cand_duration = format_hms(int(candidate.median_duration_s))
        messages["duration_profile_sim"] = (
            f"similar typical video length ({seed_duration} vs {cand_duration})"
        )

    ordered = sorted(contributions, key=lambda name: -contributions[name])
    return [messages[name] for name in ordered if contributions[name] > 0 and messages.get(name)] or [
        "no shared profile signals"
    ]


def find_similar_channels(ctx: AppContext, channel_ref: str, max_results: int = 10) -> SimilarChannelsResult:
    """Rank similar channels using at most three searches and twenty candidate profiles."""
    if type(max_results) is not int or not 1 <= max_results <= 25:
        raise YviError(
            ErrorCode.INVALID_INPUT, "max_results must be between 1 and 25", hint="Ask for 1 to 25 results."
        )

    resolved = lookup.resolve(ctx, channel_ref, expect="channel")
    found = ctx.provider.channels([resolved.id]) if resolved.id else []
    if not found:
        raise YviError(ErrorCode.NOT_FOUND, "Channel not found", hint=lookup.CHANNEL_NOT_FOUND_HINT)
    channel = found[0]
    seed = _profile(ctx, channel)
    # Resolving a legacy /c/ URL uses one search itself, so leave two for candidates in that case.
    candidates = _candidates(ctx, seed, search_budget=2 if resolved.via == "custom_search" else 3)
    weights = ctx.weights["channel"]
    profiles = [_profile(ctx, cand) for cand in _shortlist(channel, candidates, weights)]

    index = TfidfIndex.fit([seed.document, *(candidate.document for candidate in profiles)])
    seed_vec = index.vector(seed.document)
    scored = []
    for candidate in profiles:
        cand_vec = index.vector(candidate.document)
        score, contributions = score_channel(seed_vec, cand_vec, seed, candidate, weights)
        scored.append((score, candidate, cand_vec, contributions))
    scored.sort(key=lambda row: (-row[0], row[1].channel.id))

    items = [
        RankedChannel(
            rank=rank,
            channel=ChannelView.from_channel(candidate.channel),
            score=score,
            reasons=_reasons(seed, candidate, seed_vec, cand_vec, contributions),
        )
        for rank, (score, candidate, cand_vec, contributions) in enumerate(scored[:max_results], start=1)
    ]
    warnings = []
    if seed.uploads_per_30_days is None:
        warnings.append(
            "No recent public uploads were available for the seed channel. The seed uses channel metadata."
        )
    if len(items) < max_results:
        warnings.append(f"Only {len(items)} of {max_results} requested channels were available.")
    return SimilarChannelsResult(seed=ChannelView.from_channel(channel), items=items, warnings=warnings)
