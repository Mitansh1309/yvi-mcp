"""Markdown summaries for tool results (docs/contracts.md B8; IR-2, IR-3, IR-6).

- The first line always says the data is from YouTube; every row links to youtube.com (IR-6).
- Titles and other YouTube text are stripped of newlines and ``|`` and cut to 90 characters.
- Descriptions never appear in summaries (NFR-SEC-4: untrusted text stays in structured fields).
"""

# Owner: MS, Day 3

from __future__ import annotations

import re
from collections.abc import Sequence

from yvi_mcp.errors import YviError
from yvi_mcp.parsing.durations import format_hms
from yvi_mcp.quota.guard import tz_abbreviation
from yvi_mcp.server.schemas import (
    AuthStatus,
    ChannelView,
    ConstraintCheck,
    CreateResult,
    EngagementResult,
    ItemError,
    PlanResult,
    PlaylistAnalysis,
    QuotaStatus,
    RankedChannel,
    RankedVideo,
    RecommendationsResult,
    Series,
    VideoView,
)

ATTRIBUTION = "Data from YouTube; links open youtube.com."
VIDEO_HEADER = "| # | Title | Channel | Length | Published | Link | Why |\n|---|---|---|---|---|---|---|"
CHANNEL_HEADER = "| # | Channel | Subscribers | Videos | Link | Why |\n|---|---|---|---|---|---|"

_WS = re.compile(r"\s+")
BAR_WIDTH = 20
COLD_START = (
    "Not enough activity to personalise yet (fewer than 5 liked videos, subscriptions and playlist items). "
    "Like or save a few videos on YouTube, or try `search_videos` with a topic to get started."
)
_BASIS_TEXT = {
    "video_published_at": "when the liked video was published (YouTube does not say when you liked it)",
    "subscribed_at": "when you subscribed",
    "added_at": "when the video was added to your playlist",
}


def attribution_line() -> str:
    return ATTRIBUTION


def escape_cell(text: str | None, limit: int = 90) -> str:
    """One table cell: no newlines or pipes, whitespace collapsed, at most ``limit`` characters."""
    text = _WS.sub(" ", (text or "").replace("|", "/")).strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def hms(seconds: int | None) -> str:
    return "?" if seconds is None else format_hms(max(0, int(seconds)))


def _count(value: int | None) -> str:
    return "hidden" if value is None else f"{value:,}"


def video_table(items: Sequence[RankedVideo]) -> str:
    if not items:
        return "_No videos._"
    rows = [VIDEO_HEADER]
    for item in items:
        v = item.video
        why = escape_cell("; ".join(item.reasons), 140) or "-"
        title, channel = escape_cell(v.title), escape_cell(v.channel_title, 40)
        rows.append(
            f"| {item.rank} | {title} | {channel} | {hms(v.duration_s)} "
            f"| {v.published_at:%Y-%m-%d} | [watch]({v.url}) | {why} |"
        )
    return "\n".join(rows)


def channel_table(items: Sequence[RankedChannel]) -> str:
    if not items:
        return "_No channels._"
    rows = [CHANNEL_HEADER]
    for item in items:
        c = item.channel
        why = escape_cell("; ".join(item.reasons), 140) or "-"
        subs, count = _count(c.subscriber_count), _count(c.video_count)
        rows.append(
            f"| {item.rank} | {escape_cell(c.title)} | {subs} | {count} | [channel]({c.url}) | {why} |"
        )
    return "\n".join(rows)


DETAILS_HEADER = (
    "| # | Title | Channel | Length | Published | Category | Chapters | Link |\n"
    "|---|---|---|---|---|---|---|---|"
)


def details_table(videos: Sequence[VideoView]) -> str:
    """Compact table for ``get_video_details`` and channel uploads: no descriptions, chapter count only."""
    if not videos:
        return "_No videos._"
    rows = [DETAILS_HEADER]
    for n, v in enumerate(videos, start=1):
        title, channel = escape_cell(v.title), escape_cell(v.channel_title, 40)
        rows.append(
            f"| {n} | {title} | {channel} | {hms(v.duration_s)} | {v.published_at:%Y-%m-%d} "
            f"| {escape_cell(v.category_name, 30) or '-'} | {len(v.chapters)} | [watch]({v.url}) |"
        )
    return "\n".join(rows)


def item_errors(errors: Sequence[ItemError]) -> str:
    if not errors:
        return ""
    lines = ["**Could not fetch:**"]
    lines += [f"- `{escape_cell(e.ref, 60)}`: {e.code}: {escape_cell(e.message, 120)}" for e in errors]
    return "\n".join(lines)


def warning_lines(warnings: Sequence[str]) -> str:
    return "\n".join(f"> ⚠ {escape_cell(w, 200)}" for w in warnings)


def channel_line(channel: ChannelView) -> str:
    subs = "hidden" if channel.subscriber_count is None else f"{channel.subscriber_count:,}"
    videos = "?" if channel.video_count is None else f"{channel.video_count:,}"
    handle = f" ({channel.handle})" if channel.handle else ""
    return (
        f"**{escape_cell(channel.title)}**{handle}: {subs} subscribers, {videos} videos. "
        f"[channel]({channel.url})"
    )


def quota_summary(status: QuotaStatus) -> str:
    rows = ["| Bucket | Used | Remaining | Reserve | Budget | Daily limit |", "|---|---|---|---|---|---|"]
    for b in status.buckets:
        flag = " (exhausted)" if b.exhausted else ""
        rows.append(
            f"| {b.name}{flag} | {b.used:,} | {b.remaining:,} | {b.reserved:,} | {b.budget:,} | {b.limit:,} |"
        )
    local = status.resets_at_local
    parts = [
        f"Quota model: **{status.model}**.",
        "\n".join(rows),
        f"Resets at {local:%H:%M} {tz_abbreviation(local)} "
        f"({status.resets_at_utc:%H:%M} UTC, midnight Pacific).",
    ]
    if status.top_calls:
        top = ["Most expensive calls today:"]
        top += [f"- {c.tool_name}: {c.units} units, {c.search_calls} searches" for c in status.top_calls]
        parts.append("\n".join(top))
    return "\n\n".join(parts)


SCOPE_PREFIX = "https://www.googleapis.com/auth/"


def auth_table(status: AuthStatus) -> str:
    """Sign-in state for ``auth_status`` (FR-6.4). Built only from AuthStatus fields, which hold no tokens."""
    channel = {True: "yes", False: "no", None: "unknown"}[status.has_channel]
    scopes = ", ".join(s.removeprefix(SCOPE_PREFIX) for s in status.scopes) or "-"
    expiry = f"{status.token_expiry:%Y-%m-%d %H:%M} UTC" if status.token_expiry else "-"
    rows = [
        ("Mode", status.mode),
        ("Signed in", "yes" if status.authorised else "no"),
        ("Scopes", scopes),
        ("YouTube channel", channel if status.authorised else "-"),
        ("Access token expires", expiry),
        ("Token storage", status.storage),
    ]
    table = "\n".join(["| | |", "|---|---|", *[f"| {label} | {value} |" for label, value in rows]])
    if not status.authorised:
        table += "\n\nNot signed in. Run `uv run yvi-mcp auth login` in a terminal to sign in."
    return table


PLAN_HEADER = "| # | Title | Channel | Length | Link |\n|---|---|---|---|---|"


def constraints_line(plan: PlanResult) -> str:
    c = plan.constraints
    total = f"{c.total_duration_minutes:g} min total (±{c.tolerance_percent:g}%)"
    parts = [f"**{escape_cell(c.topic, 80)}**", total]
    if c.max_video_minutes is not None:
        parts.append(f"each video ≤ {c.max_video_minutes:g} min")
    if c.min_video_minutes is not None:
        parts.append(f"each video ≥ {c.min_video_minutes:g} min")
    if c.language:
        parts.append(f"language {c.language}")
    parts.append(f"at most {c.max_videos} videos")
    return "Constraints: " + ", ".join(parts) + "."


def checks_table(checks: Sequence[ConstraintCheck]) -> str:
    rows = ["| Check | Result | Detail |", "|---|---|---|"]
    rows += [
        f"| {escape_cell(c.name, 40)} | {'pass' if c.passed else 'FAIL'} | {escape_cell(c.detail, 120)} |"
        for c in checks
    ]
    return "\n".join(rows)


def plan_summary(plan: PlanResult) -> str:
    """The playlist preview (IR-3): constraints, the videos, the checks, total, cost and the yes/no line."""
    rows = [PLAN_HEADER]
    for item in plan.items:
        v = item.video
        rows.append(
            f"| {item.position} | {escape_cell(v.title)} | {escape_cell(v.channel_title, 40)} "
            f"| {hms(v.duration_s)} | [watch]({v.url}) |"
        )
    total = (
        f"**Total:** {plan.total_duration_hms} across {len(plan.items)} videos. "
        f"**Estimated creation cost:** {plan.estimated_creation_cost.units:,} units."
    )
    return with_attribution(
        constraints_line(plan),
        "\n".join(rows),
        checks_table(plan.checks),
        total,
        warning_lines(plan.warnings),
        f"**{plan.instructions}**",
    )


def create_summary(result: CreateResult) -> str:
    """After create_playlist: link, inserted count, failed items and quota used."""
    if result.idempotent_replay:
        head = "Playlist already created earlier (nothing new was written)"
    elif result.status == "created":
        head = "Playlist created"
    else:
        head = "Playlist partly created"
    lines = [
        f"{head}: **{escape_cell(result.title)}** ({result.privacy_status}). [Open on YouTube]({result.url})",
        f"Added {result.inserted} video{'' if result.inserted == 1 else 's'}. "
        f"Quota used: {result.quota.units:,} units.",
    ]
    return "\n\n".join(p for p in [*lines, item_errors(result.failed), warning_lines(result.warnings)] if p)


def recommendations_summary(result: RecommendationsResult) -> str:
    """Ranked table plus what the profile was built from, or the cold-start message (FR-3)."""
    counts = ", ".join(f"{n} {source}" for source, n in sorted(result.profile_counts.items()))
    profile = f"Profile built from: {counts or 'nothing'}."
    if result.cold_start:
        return with_attribution(COLD_START, profile, warning_lines(result.warnings))
    return with_attribution(
        f"Recommended for you ({len(result.items)}):",
        video_table(result.items),
        profile,
        warning_lines(result.warnings),
    )


def _channel_url(channel_id: str) -> str:
    return f"https://www.youtube.com/channel/{channel_id}"


def text_bars(series: Series, width: int = BAR_WIDTH) -> str:
    """A series as a fixed-width text bar chart in a code block (renders in every client)."""
    if not series.labels:
        return "_No data._"
    top = max(series.values, default=0) or 1
    label_width = max(len(label) for label in series.labels)
    lines = [
        f"{label.ljust(label_width)} | {'█' * round(value / top * width)} {value:g}"
        for label, value in zip(series.labels, series.values, strict=False)
    ]
    return "```\n" + "\n".join(lines) + "\n```"


def _signed(value: float, unit: str = "") -> str:
    return f"{value:+g}{unit}"


def engagement_summary(result: EngagementResult) -> str:
    """Top channels and categories, the duration histogram, the comparison and the timestamp note (FR-4)."""
    parts: list[str] = []
    if result.top_channels:
        rows = ["| # | Channel | Videos | Share | Link |", "|---|---|---|---|---|"]
        for i, c in enumerate(result.top_channels, 1):
            link = f"[channel]({_channel_url(c.channel_id)})"
            rows.append(f"| {i} | {escape_cell(c.title, 40)} | {c.count} | {c.share:.0%} | {link} |")
        parts += ["**Top channels**", "\n".join(rows)]
    if result.top_categories:
        rows = ["| Category | Videos | Share |", "|---|---|---|"]
        rows += [
            f"| {escape_cell(c.name, 40)} | {c.count} | {c.percent:.0f}% |" for c in result.top_categories
        ]
        parts += ["**Top categories**", "\n".join(rows)]
    if result.duration is not None and any(result.duration.histogram.values):
        d = result.duration
        stats = [f"median {hms(round(d.median_s))}" if d.median_s is not None else ""]
        stats.append(f"mean {hms(round(d.mean_s))}" if d.mean_s is not None else "")
        stats.append(f"Shorts (≤60 s) {d.shorts_share:.0%}" if d.shorts_share is not None else "")
        stats_text = ", ".join(x for x in stats if x)
        heading = "**Video length** (buckets in minutes)"
        parts.append(f"{heading}: {stats_text}" if stats_text else heading)
        parts.append(text_bars(d.histogram))
    if result.comparison is not None:
        c = result.comparison
        a, b = c.period_a, c.period_b
        bullets = [f"- Period A {a.start}–{a.end} vs period B {b.start}–{b.end}."]
        bullets.append(f"- Activity: {_signed(c.volume_delta)} items in B compared with A.")
        if c.top_channels_a or c.top_channels_b:
            top_a = c.top_channels_a[0].title if c.top_channels_a else "none"
            top_b = c.top_channels_b[0].title if c.top_channels_b else "none"
            bullets.append(f"- Top channel: {escape_cell(top_a, 40)} in A, {escape_cell(top_b, 40)} in B.")
        moved = [kv for kv in c.category_share_delta.items() if abs(kv[1]) >= 0.5]
        moves = sorted(moved, key=lambda kv: -abs(kv[1]))[:3]
        for name, delta in moves:
            bullets.append(f"- {escape_cell(name, 40)}: {_signed(round(delta, 1), ' pct points')}.")
        if c.median_duration_delta_s is not None:
            bullets.append(f"- Median length: {_signed(round(c.median_duration_delta_s))} s.")
        parts += ["**Comparison**", "\n".join(bullets)]
    if not parts:
        parts.append("_No activity found in the selected sources._")
    bases = sorted({s.timestamp_basis for s in result.trends if s.timestamp_basis})
    if bases:
        notes = "; ".join(f"{basis}: {_BASIS_TEXT.get(basis, basis)}" for basis in bases)
        parts.append(f"_Trends are dated by {notes}._")
    sizes = ", ".join(f"{n} {source}" for source, n in sorted(result.sample_sizes.items()))
    if sizes:
        caps = f" Caps applied: {', '.join(result.caps_applied)}." if result.caps_applied else ""
        parts.append(f"Sample: {sizes}.{caps}")
    return with_attribution(*parts, warning_lines(result.warnings))


def analysis_summary(result: PlaylistAnalysis) -> str:
    """Metrics table, category mix and (for a plan) the constraint checks (SK-1.3)."""
    mean = result.mean_duration_s
    rows = ["| Metric | Value |", "|---|---|"]
    rows += [
        f"| Videos | {result.count} |",
        f"| Total length | {hms(result.total_duration_s)} |",
        f"| Distinct channels | {result.distinct_channels} |",
        f"| Mean length | {hms(None if mean is None else round(mean))} |",
        f"| Longest video | {hms(result.max_duration_s)} |",
    ]
    by_share = sorted(result.category_mix.items(), key=lambda kv: -kv[1])
    mix = ", ".join(f"{escape_cell(name, 40)} {pct:.0f}%" for name, pct in by_share)
    parts = ["\n".join(rows), f"Category mix: {mix}." if mix else ""]
    if result.constraint_checks:
        parts.append(checks_table(result.constraint_checks))
    return with_attribution(*parts, warning_lines(result.warnings))


def with_attribution(*parts: str) -> str:
    """Join summary parts under the attribution line."""
    return "\n\n".join([ATTRIBUTION, *[p for p in parts if p]])


def error_text(err: YviError) -> str:
    """Text shown to users for an error (IR-4): ``CODE: message Next step: hint``."""
    return str(err)
