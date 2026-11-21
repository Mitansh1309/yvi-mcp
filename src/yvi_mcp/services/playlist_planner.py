"""Playlist planner core: gather candidates, filter them, score relevance and select a set (FR-5.3–FR-5.5).

Day 4 scope. The preview, plan store and infeasible-plan errors are added on Day 5. This module only reads
from YouTube; writing happens in ``services/playlist_creator.py``.
"""

# Owner: SH, Day 4

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal

import numpy as np

from yvi_mcp.models import SearchHit, Video
from yvi_mcp.parsing.chapters import parse_chapters
from yvi_mcp.services.text import TfidfIndex, cosine, tokenize, top_terms, video_document

if TYPE_CHECKING:
    from yvi_mcp.parsing.constraints import InterpretedConstraints
    from yvi_mcp.server.context import AppContext

PAGE_SIZE = 25  # q1 and q2 are page 1; q4 and q5 repeat them with 50 results and keep ranks 26-50 (page 2)
TERMS_QUERY_SIZE = 3
UNIT_S = 10
MAX_UPPER_S = 36_000  # 600 minutes
EXCLUSION_KEYS = (
    "not_public",
    "live_or_upcoming",
    "no_duration",
    "too_long",
    "too_short",
    "unknown_language",
    "wrong_language",
    "duplicate",
)

type Exclusion = Literal[
    "not_public",
    "live_or_upcoming",
    "no_duration",
    "too_long",
    "too_short",
    "unknown_language",
    "wrong_language",
    "duplicate",
]


@dataclass
class Candidate:
    video: Video
    search_rank: int
    result_count: int
    relevance: float = 0


@dataclass
class CandidatePool:
    candidates: list[Candidate] = field(default_factory=list)
    search_calls: int = 0
    excluded_counts: Counter = field(default_factory=Counter)


# --------------------------------------------------------------------------- candidates (B9 step 2)


def duration_bucket(max_video_minutes: float | None) -> Literal["any", "short", "medium"]:
    """``videoDuration`` for q2: ≤4 min → short, ≤20 min → medium, otherwise any."""
    if max_video_minutes is None:
        return "any"
    if max_video_minutes <= 4:
        return "short"
    if max_video_minutes <= 20:
        return "medium"
    return "any"


def exclusion(video: Video, c: InterpretedConstraints) -> Exclusion | None:
    """The first filter (B9 step 3) that ``video`` fails, or None if it passes them all."""
    if video.privacy_status != "public":
        return "not_public"
    if video.live_broadcast_content != "none":
        return "live_or_upcoming"
    if not video.duration_s:
        return "no_duration"
    if c.max_video_minutes is not None and video.duration_s > c.max_video_minutes * 60:
        return "too_long"
    if c.min_video_minutes is not None and video.duration_s < c.min_video_minutes * 60:
        return "too_short"
    if c.language is not None:
        if video.language is None:
            return None if c.allow_unknown_language else "unknown_language"
        if video.language != c.language:
            return "wrong_language"
    return None


class _Gatherer:
    def __init__(self, ctx: AppContext, c: InterpretedConstraints, seed: Video | None) -> None:
        self.ctx = ctx
        self.c = c
        self.pool = CandidatePool()
        self.seen: set[str] = {seed.id} if seed else set()

    def search(
        self, query: str, *, page: int, video_duration: Literal["any", "short", "medium"] = "any"
    ) -> list[Candidate]:
        hits = self.ctx.provider.search(
            query,
            kind="video",
            max_results=PAGE_SIZE * page,
            relevance_language=self.c.language,
            video_duration=video_duration,
        )
        self.pool.search_calls += 1
        return self.add(hits[PAGE_SIZE * (page - 1) :], len(hits))

    def add(self, hits: list[SearchHit], result_count: int) -> list[Candidate]:
        new_ids: list[str] = []
        ranks: dict[str, int] = {}
        for rank, hit in enumerate(hits, start=result_count - len(hits) + 1):
            if hit.id in self.seen or hit.id in ranks:
                self.pool.excluded_counts["duplicate"] += 1
                continue
            ranks[hit.id] = rank
            new_ids.append(hit.id)
        added = []
        if new_ids:
            for video in self.ctx.provider.videos(new_ids):
                added.append(Candidate(video, ranks[video.id], result_count))
                self.seen.add(video.id)
        self.pool.candidates.extend(added)
        return added

    def usable_seconds(self) -> int:
        return sum(
            cand.video.duration_s or 0
            for cand in self.pool.candidates
            if exclusion(cand.video, self.c) is None
        )


def _terms_query(topic: str, results: list[Candidate]) -> str:
    """Top terms of the q1 results that are not already in the topic (B9 q3)."""
    docs = [video_document(cand.video) for cand in results]
    if not docs:
        return ""
    index = TfidfIndex.fit(docs)
    centroid: Counter[str] = Counter()
    for doc in docs:
        centroid.update(index.vector(doc))
    topic_terms = set(tokenize(topic))
    terms = [
        t for t in top_terms(dict(centroid), TERMS_QUERY_SIZE + len(topic_terms)) if t not in topic_terms
    ]
    return " ".join(terms[:TERMS_QUERY_SIZE])


def gather_candidates(ctx: AppContext, c: InterpretedConstraints, seed: Video | None) -> CandidatePool:
    """Run up to 5 searches (B9 step 2), enrich hits with ``videos`` and drop duplicates.

    q1 = topic, q2 = topic with a duration bucket, q3 = top 3 terms of the q1 results, and q4/q5 = the next
    pages of q1/q2, only while the usable candidate duration is under twice the target.
    """
    gatherer = _Gatherer(ctx, c, seed)
    q1_results = gatherer.search(c.topic, page=1)
    bucket = duration_bucket(c.max_video_minutes)
    gatherer.search(c.topic, page=1, video_duration=bucket)
    if terms := _terms_query(c.topic, q1_results):
        gatherer.search(terms, page=1)
    target_s = c.total_duration_minutes * 60
    if gatherer.usable_seconds() < 2 * target_s:
        gatherer.search(c.topic, page=2)
        gatherer.search(c.topic, page=2, video_duration=bucket)
    return gatherer.pool


# --------------------------------------------------------------------------- filters (B9 step 3)


def apply_filters(pool: CandidatePool, c: InterpretedConstraints) -> CandidatePool:
    """Drop every candidate that fails a B9 filter and count it under its exclusion key."""
    kept: list[Candidate] = []
    seen: set[str] = set()
    counts = Counter(pool.excluded_counts)
    for cand in pool.candidates:
        reason = "duplicate" if cand.video.id in seen else exclusion(cand.video, c)
        if reason is None:
            kept.append(cand)
            seen.add(cand.video.id)
        else:
            counts[reason] += 1
    return CandidatePool(kept, pool.search_calls, counts)


# --------------------------------------------------------------------------- relevance (B9 step 4)


def score_relevance(
    ctx: AppContext, pool: CandidatePool, c: InterpretedConstraints, seed: Video | None
) -> CandidatePool:
    """``r = 0.7·cos(query_vec, video_doc) + 0.3·(1 − rank/len(results))``, weights from ``weights.toml``."""
    weights = (ctx.weights or {}).get("planner", {})
    w_cos = float(weights.get("relevance_cos", 0.7))
    w_rank = float(weights.get("search_rank", 0.3))

    query_doc = tokenize(c.topic)
    if seed is not None:
        query_doc += video_document(seed, parse_chapters(seed.description))
    docs = [video_document(cand.video, parse_chapters(cand.video.description)) for cand in pool.candidates]
    index = TfidfIndex.fit([query_doc, *docs])
    query_vec = index.vector(query_doc)
    for cand, doc in zip(pool.candidates, docs, strict=True):
        rank_score = 1 - cand.search_rank / cand.result_count if cand.result_count else 0.0
        cand.relevance = w_cos * cosine(query_vec, index.vector(doc)) + w_rank * rank_score
    return pool
