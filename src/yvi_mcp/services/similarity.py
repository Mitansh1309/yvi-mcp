"""Weighted video and channel similarity components (FR-1.3, FR-1.6, FR-2.4)."""

# Owner: SS, Day 4

import math
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from statistics import median

from yvi_mcp.models import Channel, Video
from yvi_mcp.parsing.durations import format_hms
from yvi_mcp.services.text import cosine


def duration_sim(a: float | None, b: float | None) -> float:
    """Logarithmic similarity of known durations, falling to zero at a ratio of ten."""
    if a is None or b is None or min(a, b) <= 0:
        return 0.0
    return max(0.0, 1 - abs(math.log(b / a)) / math.log(10))


def language_match(a: str | None, b: str | None) -> float:
    """Compare normalized language codes, giving missing metadata a neutral score."""
    if not a or not b:
        return 0.5
    return float(a == b)


def topic_jaccard(a: Iterable[str], b: Iterable[str]) -> float:
    """Return the overlap of the two sets of topic categories."""
    left, right = set(a), set(b)
    union = left | right
    return len(left & right) / len(union) if union else 0.0


def score_video(
    seed_vec: dict[str, float],
    cand_vec: dict[str, float],
    seed: Video,
    cand: Video,
    weights: Mapping[str, float],
) -> tuple[float, dict[str, float]]:
    """Return the rounded score and the weighted contribution of each feature."""
    components = {
        "text_cos": cosine(seed_vec, cand_vec),
        "category_match": float(seed.category_id is not None and seed.category_id == cand.category_id),
        "topic_jaccard": topic_jaccard(seed.topic_categories, cand.topic_categories),
        "duration_sim": duration_sim(seed.duration_s, cand.duration_s),
        "language_match": language_match(seed.language, cand.language),
    }
    contributions = {name: weights[name] * value for name, value in components.items()}
    total = math.fsum(contributions.values())
    return round(max(0.0, min(1.0, total)), 4), contributions


def shared_terms(seed_vec: dict[str, float], cand_vec: dict[str, float], k: int = 3) -> list[str]:
    """Rank shared terms by the product of their normalized weights, then by name."""
    common = seed_vec.keys() & cand_vec.keys()
    return sorted(common, key=lambda term: (-seed_vec[term] * cand_vec[term], term))[: max(0, k)]


def reasons_for_video(
    seed_vec: dict[str, float],
    cand_vec: dict[str, float],
    seed: Video,
    cand: Video,
    contributions: Mapping[str, float],
    category_name: str | None = None,
) -> list[str]:
    """Explain up to three of the score's positive contributions."""
    terms = shared_terms(seed_vec, cand_vec)
    reasons = {
        "text_cos": f"shares terms: {', '.join(terms)}" if terms else "",
        "category_match": f"same category: {category_name}" if category_name else "same category",
        "topic_jaccard": "shared topic categories",
        "language_match": f"same language ({seed.language})"
        if seed.language and cand.language
        else "limited language metadata",
    }
    if seed.duration_s is not None and cand.duration_s is not None and contributions["duration_sim"] > 0:
        reasons["duration_sim"] = (
            f"similar length ({format_hms(seed.duration_s)} vs {format_hms(cand.duration_s)})"
        )

    ordered = sorted(contributions, key=lambda name: -contributions[name])
    result = [reasons[name] for name in ordered if contributions[name] > 0 and reasons.get(name)]
    return result[:3] or ["no shared metadata signals"]


@dataclass(frozen=True)
class ChannelProfile:
    """Channel metadata and the signals derived from its recent uploads."""

    channel: Channel
    document: list[str]
    categories: dict[str, float]
    median_duration_s: float | None
    uploads_per_30_days: float | None


def category_distribution(videos: Iterable[Video]) -> dict[str, float]:
    """Return each known category's share of classified uploads."""
    counts = Counter(video.category_id for video in videos if video.category_id)
    total = counts.total()
    return {category: count / total for category, count in counts.items()}


def median_duration(videos: Iterable[Video]) -> float | None:
    """Return the median known, positive upload duration, in seconds."""
    durations = [
        video.duration_s for video in videos if video.duration_s is not None and video.duration_s > 0
    ]
    return median(durations) if durations else None


def score_channel(
    seed_vec: dict[str, float],
    cand_vec: dict[str, float],
    seed: ChannelProfile,
    candidate: ChannelProfile,
    weights: Mapping[str, float],
) -> tuple[float, dict[str, float]]:
    """Return the score and weighted contributions without using subscriber counts."""
    category_norm = math.hypot(*seed.categories.values()) * math.hypot(*candidate.categories.values())
    components = {
        "text_cos": cosine(seed_vec, cand_vec),
        "topic_jaccard": topic_jaccard(seed.channel.topic_categories, candidate.channel.topic_categories),
        "category_distribution_cos": cosine(seed.categories, candidate.categories) / category_norm
        if category_norm
        else 0.0,
        "duration_profile_sim": duration_sim(seed.median_duration_s, candidate.median_duration_s),
    }
    contributions = {name: weights[name] * value for name, value in components.items()}
    total = math.fsum(contributions.values())
    return round(max(0.0, min(1.0, total)), 4), contributions
