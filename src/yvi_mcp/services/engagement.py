"""Summarize the signed-in user's YouTube activity (FR-4)."""

# Owner: SS, Day 7

from __future__ import annotations

from bisect import bisect_right
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from itertools import chain
from statistics import mean, median
from typing import TYPE_CHECKING, Literal

from yvi_mcp.errors import ErrorCode, YviError
from yvi_mcp.server.schemas import (
    CategoryCount,
    ChannelCount,
    DurationStats,
    EngagementResult,
    Period,
    PeriodComparison,
    Series,
    TopicCount,
)
from yvi_mcp.services.recommendations import _RECOVERABLE_PROFILE_ERRORS, _SOURCES, _cap

if TYPE_CHECKING:
    from yvi_mcp.models import Video
    from yvi_mcp.server.context import AppContext

_VIDEO_LIMIT = 1000
_VIDEO_BATCH_SIZE = 50
_TIMESTAMP_BASES = {
    "likes": "video_published_at",
    "subscriptions": "subscribed_at",
    "playlist_items": "added_at",
}
_PARTIAL_ERRORS = _RECOVERABLE_PROFILE_ERRORS | {ErrorCode.INSUFFICIENT_SCOPE}
_DURATION_BUCKETS = ("<4", "4–10", "10–20", "20–40", "40–60", ">60")
# The final bucket starts at 3601 seconds, so 60 minutes is included in 40–60.
_DURATION_BOUNDARIES_S = (240, 600, 1200, 2400, 3601)


@dataclass(frozen=True)
class _Activity:
    day: date | None
    video: Video | None = None


@dataclass
class _Sample:
    activity: dict[str, list[_Activity]] = field(default_factory=dict)
    caps: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    playlists: int = 0

    def read[T](self, fetch: Callable[[], list[T]], warning: str) -> list[T]:
        try:
            return fetch()
        except YviError as exc:
            if exc.code not in _PARTIAL_ERRORS:
                raise
            if warning not in self.warnings:
                self.warnings.append(warning)
            return []

    def read_capped[T](
        self, fetch: Callable[[int], list[T]], limit: int, source: str, warning: str
    ) -> list[T]:
        records = self.read(lambda: fetch(limit), warning) if limit else []
        if len(records) == limit and source not in self.caps:
            self.caps.append(source)
        return records


def _utc_day(value: datetime | None) -> date | None:
    if value is None:
        return None
    return value.astimezone(UTC).date() if value.tzinfo else value.date()


def _video_metadata(ctx: AppContext, sample: _Sample, ids: list[str]) -> dict[str, Video]:
    if len(ids) > _VIDEO_LIMIT:
        sample.caps.append("video_metadata")
    ids = ids[:_VIDEO_LIMIT]
    found = {}
    for start in range(0, len(ids), _VIDEO_BATCH_SIZE):
        batch = ids[start : start + _VIDEO_BATCH_SIZE]
        videos = sample.read(
            lambda batch=batch: ctx.provider.videos(batch), "Some video metadata could not be loaded."
        )
        found.update((video.id, video) for video in videos)
    return found


def _load_sample(ctx: AppContext, sources: set[str]) -> _Sample:
    sample = _Sample()
    weights = ctx.weights["recommend"]
    liked = []
    saved = []

    if "likes" in sources:
        liked = sample.read_capped(
            ctx.provider.liked_videos,
            _cap(weights, "max_likes", 200),
            "likes",
            "Liked videos could not be loaded.",
        )

    if "subscriptions" in sources:
        subscriptions = sample.read_capped(
            ctx.provider.my_subscriptions,
            _cap(weights, "max_subscriptions", 200),
            "subscriptions",
            "Subscriptions could not be loaded.",
        )
        sample.activity["subscriptions"] = [_Activity(_utc_day(sub.subscribed_at)) for sub in subscriptions]

    if "playlists" in sources:
        playlists = sample.read_capped(
            ctx.provider.my_playlists,
            _cap(weights, "max_playlists", 20),
            "playlists",
            "Your playlists could not be loaded.",
        )
        sample.playlists = len(playlists)
        item_limit = _cap(weights, "max_playlist_items", 50)
        for playlist in playlists:
            saved.extend(
                sample.read_capped(
                    lambda limit, playlist_id=playlist.id: ctx.provider.playlist_items(playlist_id, limit),
                    item_limit,
                    "playlist_items",
                    "Some saved playlist items could not be loaded.",
                )
            )

    ids = list(dict.fromkeys(chain((video.id for video in liked), (item.video_id for item in saved))))
    videos = _video_metadata(ctx, sample, ids)
    if "likes" in sources:
        sample.activity["likes"] = [
            _Activity(_utc_day(video.published_at), videos.get(video.id, video)) for video in liked
        ]
    if "playlists" in sources:
        sample.activity["playlist_items"] = [
            _Activity(_utc_day(item.added_at), videos.get(item.video_id)) for item in saved
        ]
    return sample


def _top_channels(videos: list[Video], top_k: int) -> list[ChannelCount]:
    counts = Counter(video.channel_id for video in videos if video.channel_id)
    total = counts.total()
    names = {video.channel_id: video.channel_title for video in videos if video.channel_title}
    ordered = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    return [
        ChannelCount(
            channel_id=identifier, title=names.get(identifier, identifier), count=count, share=count / total
        )
        for identifier, count in ordered[:top_k]
    ]


def _category_counts(videos: list[Video]) -> Counter[str]:
    return Counter(video.category_id for video in videos if video.category_id)


def _categories(counts: Counter[str], names: dict[str, str]) -> list[CategoryCount]:
    total = counts.total()
    ordered = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    return [
        CategoryCount(
            category_id=identifier,
            name=names.get(identifier, f"Category {identifier}"),
            count=count,
            percent=100 * count / total,
        )
        for identifier, count in ordered
    ]


def _topics(videos: list[Video]) -> list[TopicCount]:
    counts = Counter(topic for video in videos for topic in set(video.topic_categories) if topic)
    return [
        TopicCount(topic=topic, count=count)
        for topic, count in sorted(counts.items(), key=lambda t: (-t[1], t[0]))
    ]


def _time_label(day: date, granularity: str) -> str:
    if granularity == "month":
        return f"{day.year:04d}-{day.month:02d}"
    year, week, _ = day.isocalendar()
    return f"{year:04d}-W{week:02d}"


def _trends(sample: _Sample, granularity: str) -> list[Series]:
    series = []
    for source, basis in _TIMESTAMP_BASES.items():
        if source not in sample.activity:
            continue
        counts = Counter(
            _time_label(activity.day, granularity) for activity in sample.activity[source] if activity.day
        )
        labels = sorted(counts)
        series.append(
            Series(
                source=source,
                timestamp_basis=basis,
                granularity=granularity,
                labels=labels,
                values=[counts[label] for label in labels],
            )
        )
    return series


def _period(start: str | date | None, end: str | date | None, name: str) -> Period | None:
    if start is None and end is None:
        return None
    try:
        start = date.fromisoformat(start) if isinstance(start, str) else start
        end = date.fromisoformat(end) if isinstance(end, str) else end
        if type(start) is date and type(end) is date and start <= end:
            return Period(start=start, end=end)
    except ValueError:
        pass
    raise YviError(
        ErrorCode.INVALID_INPUT,
        f"Period {name} needs valid dates with the end on or after the start.",
        hint="Provide both dates as YYYY-MM-DD.",
    )


def _observed_videos(activities: list[_Activity]) -> list[Video]:
    return [activity.video for activity in activities if activity.video is not None]


def _durations(videos: list[Video]) -> list[int]:
    return [video.duration_s for video in videos if video.duration_s is not None]


def _duration_stats(videos: list[Video]) -> DurationStats:
    durations = _durations(videos)
    counts = Counter(bisect_right(_DURATION_BOUNDARIES_S, seconds) for seconds in durations)
    histogram = Series(
        source="all",
        granularity="bucket",
        labels=list(_DURATION_BUCKETS),
        values=[counts[index] for index in range(len(_DURATION_BUCKETS))],
    )
    if not durations:
        return DurationStats(histogram=histogram)
    return DurationStats(
        histogram=histogram,
        mean_s=mean(durations),
        median_s=median(durations),
        shorts_share=sum(seconds <= 60 for seconds in durations) / len(durations),
    )


def _in_period(activities: list[_Activity], period: Period) -> list[_Activity]:
    return [
        activity for activity in activities if activity.day and period.start <= activity.day <= period.end
    ]


def _compare(
    activities: list[_Activity],
    period_a: Period,
    period_b: Period,
    top_k: int,
    category_names: dict[str, str],
) -> PeriodComparison:
    sample_a = _in_period(activities, period_a)
    sample_b = _in_period(activities, period_b)
    videos_a = _observed_videos(sample_a)
    videos_b = _observed_videos(sample_b)
    shares_a = {row.name: row.percent for row in _categories(_category_counts(videos_a), category_names)}
    shares_b = {row.name: row.percent for row in _categories(_category_counts(videos_b), category_names)}
    durations_a, durations_b = _durations(videos_a), _durations(videos_b)
    return PeriodComparison(
        period_a=period_a,
        period_b=period_b,
        volume_delta=len(sample_b) - len(sample_a),
        top_channels_a=_top_channels(videos_a, top_k),
        top_channels_b=_top_channels(videos_b, top_k),
        category_share_delta={
            name: shares_b.get(name, 0.0) - shares_a.get(name, 0.0)
            for name in sorted(shares_a.keys() | shares_b.keys())
        },
        median_duration_delta_s=median(durations_b) - median(durations_a)
        if durations_a and durations_b
        else None,
    )


def analyse_engagement(
    ctx: AppContext,
    period_a_start: str | date | None = None,
    period_a_end: str | date | None = None,
    period_b_start: str | date | None = None,
    period_b_end: str | date | None = None,
    granularity: Literal["week", "month"] = "month",
    top_k: int = 10,
    include_sources: tuple[str, ...] = _SOURCES,
) -> EngagementResult:
    """Compute chart-ready engagement metrics from bounded reads of the selected sources."""
    if type(top_k) is not int or not 1 <= top_k <= 50:
        raise YviError(
            ErrorCode.INVALID_INPUT, "top_k must be between 1 and 50", hint="Ask for 1 to 50 channels."
        )
    if granularity not in ("week", "month"):
        raise YviError(ErrorCode.INVALID_INPUT, "Invalid granularity", hint="Choose week or month.")
    sources = set(include_sources)
    if not sources.issubset(_SOURCES):
        raise YviError(
            ErrorCode.INVALID_INPUT,
            "Unknown engagement source",
            hint="Choose from likes, subscriptions and playlists.",
        )
    period_a = _period(period_a_start, period_a_end, "A")
    period_b = _period(period_b_start, period_b_end, "B")

    ctx.token_manager.access_token("read")
    sample = _load_sample(ctx, sources)
    activities = list(chain.from_iterable(sample.activity.values()))
    videos = _observed_videos(activities)
    counts = _category_counts(videos)
    if counts and ctx.categories is None:
        ctx.category_name(next(iter(counts)))
        if ctx.categories is None:
            sample.warnings.append("Category names could not be loaded.")
    category_names = ctx.categories or {}
    comparison = (
        _compare(activities, period_a, period_b, top_k, category_names) if period_a and period_b else None
    )
    return EngagementResult(
        top_channels=_top_channels(videos, top_k),
        top_categories=_categories(counts, category_names),
        topic_categories=_topics(videos),
        trends=_trends(sample, granularity),
        duration=_duration_stats(videos),
        comparison=comparison,
        sample_sizes={key: len(sample.activity.get(key, ())) for key in _TIMESTAMP_BASES}
        | {"playlists": sample.playlists, "videos_with_metadata": len(videos)},
        caps_applied=sample.caps,
        warnings=sample.warnings,
    )
