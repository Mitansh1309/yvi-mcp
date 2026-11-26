"""Playlist planner: gather candidates, filter, score, select, and build a checked preview (FR-5.1–FR-5.7).

``plan_playlist`` stores the preview in the plan store with a single-use confirmation token, or raises
``CONSTRAINTS_UNSATISFIABLE`` with the binding constraint. This module only reads from YouTube; writing
happens in ``services/playlist_creator.py``.
"""

# Owner: SH, Days 4-5

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Literal

import numpy as np

from yvi_mcp.errors import ErrorCode, YviError
from yvi_mcp.models import SearchHit, Video, normalise_language
from yvi_mcp.parsing.chapters import parse_chapters
from yvi_mcp.parsing.constraints import merge_constraints, parse_playlist_request
from yvi_mcp.parsing.durations import format_hms
from yvi_mcp.server.schemas import (
    ConstraintCheck,
    PlanConstraints,
    PlanItem,
    PlanResult,
    QuotaUsage,
    VideoView,
)
from yvi_mcp.services.lookup import to_video_view
from yvi_mcp.services.plan_store import Plan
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
    if video.language is None:
        if not c.allow_unknown_language:
            return "unknown_language"
    elif c.language is not None and video.language != c.language:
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


# --------------------------------------------------------------------------- selection (B9 step 5)


def _knapsack(
    units: np.ndarray, values: np.ndarray, max_items: int, capacity: int
) -> tuple[np.ndarray, np.ndarray]:
    """Best value for every (item count, exact unit total), plus the per-item "taken" table."""
    best = np.full((max_items + 1, capacity + 1), -np.inf)
    best[0, 0] = 0.0
    taken = np.zeros((len(units), max_items + 1, capacity + 1), dtype=bool)
    buffer = np.empty((max_items, capacity + 1))
    reach = 0  # largest unit total reachable so far
    for i, (w, v) in enumerate(zip(units, values, strict=True)):
        if w > capacity:
            continue
        rows = min(i + 1, max_items)  # at most i + 1 items can be in a set after item i
        cols = min(reach, capacity - w) + 1
        reach = min(reach + w, capacity)
        # Add item i to a set with one item fewer; all in place, no new arrays.
        candidate = np.add(best[:rows, :cols], v, out=buffer[:rows, :cols])
        better = taken[i, 1 : rows + 1, w : w + cols]
        np.greater(candidate, best[1 : rows + 1, w : w + cols], out=better)
        np.copyto(best[1 : rows + 1, w : w + cols], candidate, where=better)
    return best, taken


def _reconstruct(taken: np.ndarray, units: np.ndarray, count: int, total: int) -> list[int]:
    chosen = []
    for i in range(len(units) - 1, -1, -1):
        if count > 0 and total >= 0 and taken[i, count, total]:
            chosen.append(i)
            count -= 1
            total -= int(units[i])
    return chosen


def _best_subset(
    durations: np.ndarray, values: np.ndarray, lower_s: int, upper_s: int, max_items: int
) -> list[int]:
    units = np.ceil(durations / UNIT_S).astype(int)
    max_items = min(max_items, len(units))
    # Rounding up adds less than one unit per item, so a set of k items whose exact total fits the window
    # has a unit total of at most upper_s // UNIT_S + k. The exact total is re-checked for every set.
    capacity = upper_s // UNIT_S + max_items
    best, taken = _knapsack(units, values, max_items, capacity)
    reachable = np.isfinite(best) & (np.arange(capacity + 1) * UNIT_S >= lower_s)
    reachable[0, :] = False  # the empty set is never a plan
    counts, totals = np.nonzero(reachable)
    for j in np.lexsort((counts, -totals, -best[counts, totals])):  # best value first, then longer total
        chosen = _reconstruct(taken, units, int(counts[j]), int(totals[j]))
        exact = int(durations[chosen].sum())
        if lower_s <= exact <= upper_s:  # re-check exact seconds after rounding up to units
            return chosen
    return []


def select(
    durations_s: list[int],
    relevance: list[float],
    ids: list[str],
    lower_s: int,
    upper_s: int,
    max_items: int,
) -> list[int]:
    """0/1 knapsack over 10-second units maximising Σ relevance with the total in ``[lower_s, upper_s]``.

    Returns the chosen indices (ascending) into the input lists, or ``[]`` if no set fits. Durations are
    rounded up to whole units and the exact total is re-checked. The item count is part of the table, so the
    best set with at most ``max_items`` videos is found directly. Ties are broken by video id, so input order
    does not matter.
    """
    if not len(durations_s) == len(relevance) == len(ids):
        raise ValueError("durations_s, relevance and ids must have the same length")
    if upper_s > MAX_UPPER_S:
        raise ValueError(f"upper_s must be at most {MAX_UPPER_S} seconds (600 minutes)")
    if max_items < 1 or upper_s < lower_s or upper_s <= 0:
        return []

    if not ids:
        return []
    order = sorted(range(len(ids)), key=lambda i: ids[i])  # tie-break by video id
    durations = np.array([durations_s[i] for i in order], dtype=float)
    values = np.array([relevance[i] for i in order], dtype=float)
    return sorted(order[k] for k in _best_subset(durations, values, lower_s, upper_s, max_items))


def total_window(c: InterpretedConstraints) -> tuple[int, int]:
    """``[T·(1−tol), T]`` in seconds for the constraints' total duration and tolerance."""
    upper = int(round(c.total_duration_minutes * 60))
    lower = int(math.ceil(upper * (1 - c.tolerance_percent / 100)))
    return lower, upper


def _select_from(pool: CandidatePool, c: InterpretedConstraints) -> list[Candidate]:
    """The selected candidates for ``c``'s window and item limit, or ``[]`` if none fit."""
    lower, upper = total_window(c)
    cands = pool.candidates
    chosen = select(
        [cand.video.duration_s or 0 for cand in cands],
        [cand.relevance for cand in cands],
        [cand.video.id for cand in cands],
        lower,
        upper,
        c.max_videos,
    )
    return [cands[i] for i in chosen]


# --------------------------------------------------------------------------- preview (B9 steps 1, 6)


def _h_mm_ss(seconds: int) -> str:
    h, rest = divmod(int(seconds), 3600)
    m, s = divmod(rest, 60)
    return f"{h}:{m:02d}:{s:02d}"


def _minutes(value: float) -> str:
    return f"{value:g} min"


def _view_language(video: VideoView) -> str | None:
    """Same rule as ``Video.language``: audio language, else metadata language, as a two-letter code."""
    return normalise_language(video.default_audio_language) or normalise_language(video.default_language)


def build_checks(c: InterpretedConstraints, items: list[PlanItem]) -> list[ConstraintCheck]:
    """One pass/fail check per constraint for the preview (FR-5.5)."""
    durations = [item.video.duration_s or 0 for item in items]
    total = sum(durations)
    lower, upper = total_window(c)
    ids = [item.video.id for item in items]
    longest = max(durations, default=0)
    shortest = min(durations, default=0)
    languages = sorted({_view_language(item.video) or "unknown" for item in items})
    window = f"{_h_mm_ss(total)} in [{_h_mm_ss(lower)}, {_h_mm_ss(upper)}]"

    checks = [ConstraintCheck(name="total_duration", passed=lower <= total <= upper, detail=window)]
    if c.max_video_minutes is None:
        checks.append(ConstraintCheck(name="max_video_minutes", passed=True, detail="no limit"))
    else:
        checks.append(
            ConstraintCheck(
                name="max_video_minutes",
                passed=longest <= c.max_video_minutes * 60,
                detail=f"longest {_h_mm_ss(longest)}, limit {_minutes(c.max_video_minutes)}",
            )
        )
    if c.min_video_minutes is None:
        checks.append(ConstraintCheck(name="min_video_minutes", passed=True, detail="no limit"))
    else:
        checks.append(
            ConstraintCheck(
                name="min_video_minutes",
                passed=shortest >= c.min_video_minutes * 60,
                detail=f"shortest {_h_mm_ss(shortest)}, limit {_minutes(c.min_video_minutes)}",
            )
        )
    if c.language is None:
        checks.append(ConstraintCheck(name="language", passed=True, detail="any language"))
    else:
        allowed = {c.language, "unknown"} if c.allow_unknown_language else {c.language}
        checks.append(
            ConstraintCheck(
                name="language",
                passed=set(languages) <= allowed,
                detail=f"wanted {c.language}, found {', '.join(languages) or 'none'}",
            )
        )
    checks.append(
        ConstraintCheck(
            name="max_videos", passed=len(items) <= c.max_videos, detail=f"{len(items)} of {c.max_videos}"
        )
    )
    checks.append(
        ConstraintCheck(
            name="no_duplicates",
            passed=len(set(ids)) == len(ids),
            detail=f"{len(set(ids))} distinct of {len(ids)}",
        )
    )
    return checks


def creation_cost(count: int) -> QuotaUsage:
    """Units to create the playlist: one ``playlists.insert`` plus one ``playlistItems.insert`` per video."""
    return QuotaUsage(units=50 + 50 * count)


def instructions_text(cost: QuotaUsage) -> str:
    """The B8 confirmation line shown under the preview."""
    return f"Reply yes to create this playlist (private by default). Estimated cost: {cost.units} units."


def _seed(ctx: AppContext, seed_video_id: str | None) -> Video | None:
    if not seed_video_id:
        return None
    found = ctx.provider.videos([seed_video_id])
    if not found:
        raise YviError(
            ErrorCode.NOT_FOUND,
            f"seed_video_id: video {seed_video_id} not found, private or deleted",
            hint="Check the video id or leave seed_video_id out",
        )
    return found[0]


def plan_playlist(ctx: AppContext, request: str | None = None, **structured: Any) -> PlanResult:
    """Build a checked playlist preview and store it with a single-use confirmation token (FR-5.1–5.7).

    Structured values win over values parsed from ``request``. Nothing is written to YouTube here. If no set
    of videos fits, ``CONSTRAINTS_UNSATISFIABLE`` is raised and nothing is stored.
    """
    seed_video_id = structured.pop("seed_video_id", None)
    parsed = parse_playlist_request(request or "")
    c = merge_constraints(parsed, structured)
    seed = _seed(ctx, seed_video_id)

    pool = gather_candidates(ctx, c, seed)
    kept = score_relevance(ctx, apply_filters(pool, c), c, seed)
    chosen = _select_from(kept, c)
    if not chosen:
        raise _unsatisfiable(pool, kept, c, seed, ctx)

    chosen.sort(key=lambda cand: (-cand.relevance, cand.video.id))  # B9 step 6
    items = [
        PlanItem(position=i, video=to_video_view(ctx, cand.video), relevance=round(cand.relevance, 4))
        for i, cand in enumerate(chosen, start=1)
    ]
    total = sum(item.video.duration_s or 0 for item in items)
    cost = creation_cost(len(items))
    constraints = PlanConstraints(**c.model_dump())
    plan = Plan(constraints=constraints, items=items)
    plan_id, token = ctx.plan_store.create(plan)

    warnings = [f"Not understood: {phrase}" for phrase in parsed.unparsed]
    return PlanResult(
        plan_id=plan_id,
        confirmation_token=token,
        expires_at=plan.expires_at,
        constraints=constraints,
        items=items,
        total_duration_s=total,
        total_duration_hms=format_hms(total),
        checks=build_checks(c, items),
        excluded_counts=dict(kept.excluded_counts),
        estimated_creation_cost=cost,
        instructions=instructions_text(cost),
        warnings=warnings,
    )


# --------------------------------------------------------------------------- infeasible (B9 step 7)


def best_achievable(pool: CandidatePool, c: InterpretedConstraints) -> list[Candidate]:
    """The set with the longest total that is still ≤ the target, within the item limit."""
    _, upper = total_window(c)
    cands = pool.candidates
    durations = [cand.video.duration_s or 0 for cand in cands]
    chosen = select(
        durations, [float(d) for d in durations], [cand.video.id for cand in cands], 0, upper, c.max_videos
    )
    return [cands[i] for i in chosen]


_HINTS = {
    "language": "Allow other languages (or allow_unknown_language), or ask for a shorter playlist",
    "max_video_minutes": "Allow longer videos (raise max_video_minutes), or ask for a shorter playlist",
    "not enough matching videos": "Ask for a shorter playlist, a broader topic or a wider tolerance_percent",
}


def binding_constraint(
    ctx: AppContext, pool: CandidatePool, c: InterpretedConstraints, seed: Video | None
) -> str:
    """The first relaxation (language → max length) that makes the plan feasible, else the shortage."""
    relaxations: list[tuple[str, dict[str, Any]]] = []
    if c.language is not None or not c.allow_unknown_language:
        relaxations.append(("language", {"language": None, "allow_unknown_language": True}))
    if c.max_video_minutes is not None:
        relaxations.append(("max_video_minutes", {"max_video_minutes": None}))
    for name, update in relaxations:
        relaxed = c.model_copy(update=update)
        if _select_from(score_relevance(ctx, apply_filters(pool, relaxed), relaxed, seed), relaxed):
            return name
    return "not enough matching videos"


def _unsatisfiable(
    pool: CandidatePool, kept: CandidatePool, c: InterpretedConstraints, seed: Video | None, ctx: AppContext
) -> YviError:
    best = best_achievable(kept, c)
    total = sum(cand.video.duration_s or 0 for cand in best)
    binding = binding_constraint(ctx, pool, c, seed)
    return YviError(
        ErrorCode.CONSTRAINTS_UNSATISFIABLE,
        f"Best achievable total is {_h_mm_ss(total)} with {len(best)} videos; binding constraint: {binding}",
        hint=_HINTS[binding],
        details={
            "best_total_s": total,
            "best_count": len(best),
            "binding_constraint": binding,
            "excluded_counts": dict(kept.excluded_counts),
        },
    )
