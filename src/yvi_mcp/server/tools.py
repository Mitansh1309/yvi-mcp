"""MCP tool registrations (docs/contracts.md B8; IR-1, IR-2, IR-6, IR-8, IR-9).

Only MS edits this file. Every tool validates its input from the type hints and ``Field`` constraints,
runs its service through ``runner.run_tool`` (quota estimate and guard, call context, logging, errors) and
returns a ``server.schemas`` model whose ``summary`` is built here with ``server.formatting``.
"""

# Owner: MS, Day 2 (lookup/quota tools Day 4; similar videos, auth status Day 5; playlist tools Day 6)

from typing import Annotated, Literal

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from pydantic import Field

from yvi_mcp.server import formatting as fmt
from yvi_mcp.server.context import AppContext
from yvi_mcp.server.runner import run_tool
from yvi_mcp.server.schemas import (
    AuthStatus,
    ChannelDetailsResult,
    PlanResult,
    QuotaStatus,
    ResolveResult,
    SearchResult,
    SimilarChannelsResult,
    SimilarVideosResult,
    VideoDetailsResult,
)
from yvi_mcp.services import (
    lookup,
    playlist_planner,
    quota_status,
    similar_channels,
    similar_videos,
)

# IR-8: every tool except create_playlist is read-only, non-destructive, idempotent, open-world.
READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=True)
READ_ONLY_LOCAL = ToolAnnotations(
    readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False
)
DESTRUCTIVE = ToolAnnotations(
    readOnlyHint=False, destructiveHint=True, idempotentHint=False, openWorldHint=True
)

Fresh = Annotated[bool, Field(description="Skip the cache and fetch from YouTube again (costs quota).")]


# --------------------------------------------------------------------------- summaries


def _resolve_summary(r: ResolveResult) -> ResolveResult:
    r.summary = fmt.with_attribution(f"Resolved {r.kind} `{r.id}` (via {r.via}): {r.url}")
    return r


def _details_summary(r: VideoDetailsResult) -> VideoDetailsResult:
    r.summary = fmt.with_attribution(
        fmt.details_table(r.videos), fmt.item_errors(r.errors), fmt.warning_lines(r.warnings)
    )
    return r


def _channel_summary(r: ChannelDetailsResult) -> ChannelDetailsResult:
    uploads = f"Recent uploads:\n\n{fmt.details_table(r.recent_uploads)}" if r.recent_uploads else ""
    r.summary = fmt.with_attribution(fmt.channel_line(r.channel), uploads, fmt.warning_lines(r.warnings))
    return r


def _search_summary(r: SearchResult) -> SearchResult:
    r.summary = fmt.with_attribution(fmt.video_table(r.items), fmt.warning_lines(r.warnings))
    return r


def _quota_summary(r: QuotaStatus) -> QuotaStatus:
    r.summary = fmt.quota_summary(r)
    return r


def _similar_summary(r: SimilarVideosResult) -> SimilarVideosResult:
    seed = r.seed
    heading = (
        f"Videos similar to **{fmt.escape_cell(seed.title)}** by {fmt.escape_cell(seed.channel_title, 40)} "
        f"([watch]({seed.url})), from {r.candidates_considered} candidates:"
    )
    r.summary = fmt.with_attribution(heading, fmt.video_table(r.items), fmt.warning_lines(r.warnings))
    return r


def _auth_summary(r: AuthStatus) -> AuthStatus:
    r.summary = fmt.auth_table(r)
    return r


def _channels_summary(r: SimilarChannelsResult) -> SimilarChannelsResult:
    seed = r.seed
    heading = f"Channels similar to **{fmt.escape_cell(seed.title)}** ([channel]({seed.url})):"
    r.summary = fmt.with_attribution(heading, fmt.channel_table(r.items), fmt.warning_lines(r.warnings))
    return r


def _plan_summary(r: PlanResult) -> PlanResult:
    r.summary = fmt.plan_summary(r)
    return r


# --------------------------------------------------------------------------- registration


def register(mcp: FastMCP, ctx: AppContext) -> None:
    """Register every tool on ``mcp``, all sharing one runtime context."""

    @mcp.tool(
        name="resolve_input",
        description=(
            "Turn a YouTube video or channel URL, @handle or ID into a canonical ID and link. "
            "URLs and IDs cost no quota; handles cost 1 unit and /c/ custom URLs 1 search."
        ),
        annotations=READ_ONLY,
    )
    def resolve_input(
        ref: Annotated[
            str, Field(max_length=500, description="A YouTube URL, @handle, video ID or channel ID")
        ],
        expect: Annotated[
            Literal["video", "channel"] | None, Field(description="Reject the input unless it is this kind")
        ] = None,
    ) -> ResolveResult:
        params = {"ref": ref, "expect": expect}
        return run_tool(
            ctx, "resolve_input", params, lambda: _resolve_summary(lookup.resolve(ctx, ref, expect))
        )

    @mcp.tool(
        name="get_video_details",
        description=(
            "Metadata for 1 to 50 YouTube videos: title, channel, length, date, category, tags, languages, "
            "statistics, chapters and a short description. Bad or missing IDs are reported per item."
        ),
        annotations=READ_ONLY,
    )
    def get_video_details(
        refs: Annotated[list[str], Field(min_length=1, max_length=50, description="Video URLs or IDs")],
        description_chars: Annotated[
            int, Field(ge=0, le=5000, description="Description length to return")
        ] = 1000,
        fresh: Fresh = False,
    ) -> VideoDetailsResult:
        params = {"refs": refs, "description_chars": description_chars, "fresh": fresh}
        return run_tool(
            ctx,
            "get_video_details",
            params,
            lambda: _details_summary(lookup.get_video_details(ctx, refs, description_chars)),
        )

    @mcp.tool(
        name="get_channel_details",
        description="A YouTube channel's metadata and recent uploads, from a URL, @handle or channel ID.",
        annotations=READ_ONLY,
    )
    def get_channel_details(
        ref: Annotated[str, Field(max_length=500, description="Channel URL, @handle or channel ID")],
        recent_uploads: Annotated[
            int, Field(ge=0, le=50, description="How many recent uploads to list")
        ] = 10,
        fresh: Fresh = False,
    ) -> ChannelDetailsResult:
        params = {"ref": ref, "recent_uploads": recent_uploads, "fresh": fresh}
        return run_tool(
            ctx,
            "get_channel_details",
            params,
            lambda: _channel_summary(lookup.get_channel_details(ctx, ref, recent_uploads)),
        )

    @mcp.tool(
        name="search_videos",
        description=(
            "Search YouTube videos by keywords, optionally filtered by length, language and publish date. "
            "Costs 1 search call."
        ),
        annotations=READ_ONLY,
    )
    def search_videos(
        query: Annotated[str, Field(min_length=1, max_length=200, description="What to search for")],
        max_results: Annotated[int, Field(ge=1, le=50)] = 10,
        max_duration_minutes: Annotated[float | None, Field(gt=0, le=1440)] = None,
        min_duration_minutes: Annotated[float | None, Field(ge=0, le=1440)] = None,
        language: Annotated[
            str | None, Field(max_length=30, description="Language name or 2-letter code, e.g. Hindi or hi")
        ] = None,
        published_after: Annotated[
            str | None, Field(max_length=10, description="ISO date, e.g. 2025-01-31")
        ] = None,
        fresh: Fresh = False,
    ) -> SearchResult:
        params = {"query": query, "max_results": max_results, "fresh": fresh}
        return run_tool(
            ctx,
            "search_videos",
            params,
            lambda: _search_summary(
                lookup.search_videos(
                    ctx,
                    query,
                    max_results=max_results,
                    max_duration_minutes=max_duration_minutes,
                    min_duration_minutes=min_duration_minutes,
                    language=language,
                    published_after=published_after,
                )
            ),
        )

    @mcp.tool(
        name="get_quota_status",
        description=(
            "Today's YouTube API quota: used, remaining and reserved per bucket, when it resets, "
            "and the most expensive calls. Costs no quota."
        ),
        annotations=READ_ONLY_LOCAL,
    )
    def get_quota_status() -> QuotaStatus:
        return run_tool(
            ctx, "get_quota_status", {}, lambda: _quota_summary(quota_status.get_quota_status(ctx))
        )

    @mcp.tool(
        name="find_similar_videos",
        description=(
            "Find YouTube videos similar to a given video, ranked by topic, title, tags, category, language, "
            "length and recency (never by views or likes). Each result says why it matched. "
            "Costs up to 3 search calls and 10 units."
        ),
        annotations=READ_ONLY,
    )
    def find_similar_videos(
        video_ref: Annotated[str, Field(max_length=500, description="The seed video's URL or ID")],
        max_results: Annotated[int, Field(ge=1, le=50)] = 10,
        max_duration_minutes: Annotated[
            float | None, Field(gt=0, le=1440, description="Only videos at most this long")
        ] = None,
        language: Annotated[
            str | None, Field(max_length=30, description="Language name or 2-letter code, e.g. Hindi or hi")
        ] = None,
        published_after: Annotated[
            str | None, Field(max_length=10, description="ISO date, e.g. 2025-01-31")
        ] = None,
        exclude_channel_ids: Annotated[
            list[str], Field(max_length=50, description="Channel IDs to leave out")
        ] = [],  # noqa: B006 - FastMCP copies defaults per call; contract B8 default
        same_channel_allowed: Annotated[
            bool, Field(description="Allow results from the seed video's own channel")
        ] = True,
    ) -> SimilarVideosResult:
        params = {"video_ref": video_ref, "max_results": max_results}
        return run_tool(
            ctx,
            "find_similar_videos",
            params,
            lambda: _similar_summary(
                similar_videos.find_similar_videos(
                    ctx,
                    video_ref,
                    max_results=max_results,
                    max_duration_minutes=max_duration_minutes,
                    language=language,
                    published_after=published_after,
                    exclude_channel_ids=exclude_channel_ids,
                    same_channel_allowed=same_channel_allowed,
                )
            ),
        )

    @mcp.tool(
        name="auth_status",
        description=(
            "Whether the user is signed in to YouTube, with which permissions, whether the account has a "
            "channel and when access expires. Never shows tokens. Costs no quota."
        ),
        annotations=READ_ONLY_LOCAL,
    )
    def auth_status() -> AuthStatus:
        return run_tool(ctx, "auth_status", {}, lambda: _auth_summary(ctx.token_manager.status()))

    @mcp.tool(
        name="find_similar_channels",
        description=(
            "Find YouTube channels similar to a given channel, by topics, upload keywords, categories and "
            "typical video length (never by subscriber count). Each result says why it matched. "
            "Costs up to 3 search calls and 60 units."
        ),
        annotations=READ_ONLY,
    )
    def find_similar_channels(
        channel_ref: Annotated[str, Field(max_length=500, description="Channel URL, @handle or channel ID")],
        max_results: Annotated[int, Field(ge=1, le=25)] = 10,
    ) -> SimilarChannelsResult:
        params = {"channel_ref": channel_ref, "max_results": max_results}
        return run_tool(
            ctx,
            "find_similar_channels",
            params,
            lambda: _channels_summary(
                similar_channels.find_similar_channels(ctx, channel_ref, max_results=max_results)
            ),
        )

    @mcp.tool(
        name="plan_playlist",
        description=(
            "Plan a YouTube playlist from a plain-language request (e.g. '2 hours of linear algebra, "
            "no video over 20 minutes, in English') or structured fields, and return a checked preview "
            "with a confirmation token. Nothing is created. Show the preview to the user and wait for an "
            "explicit yes. Costs up to 5 search calls and 20 units."
        ),
        annotations=READ_ONLY,
    )
    def plan_playlist(
        request: Annotated[
            str | None, Field(max_length=1000, description="The request in the user's own words")
        ] = None,
        topic: Annotated[str | None, Field(max_length=200, description="What the videos are about")] = None,
        total_duration_minutes: Annotated[
            float | None, Field(ge=5, le=600, description="Target total length in minutes")
        ] = None,
        max_video_minutes: Annotated[float | None, Field(gt=0, le=1440)] = None,
        min_video_minutes: Annotated[float | None, Field(ge=0, le=1440)] = None,
        language: Annotated[
            str | None, Field(max_length=30, description="Language name or 2-letter code, e.g. Hindi or hi")
        ] = None,
        max_videos: Annotated[
            int | None, Field(ge=1, le=50, description="At most this many (default 50)")
        ] = None,
        tolerance_percent: Annotated[
            float | None, Field(ge=0, le=50, description="Allowed deviation from the total (default 10)")
        ] = None,
        allow_unknown_language: Annotated[
            bool | None, Field(description="Allow videos whose language is unknown (default false)")
        ] = None,
        title: Annotated[str | None, Field(max_length=150, description="Playlist title")] = None,
        seed_video_id: Annotated[
            str | None, Field(max_length=20, description="A video the playlist should be like (left out)")
        ] = None,
    ) -> PlanResult:
        given = {
            "topic": topic,
            "total_duration_minutes": total_duration_minutes,
            "max_video_minutes": max_video_minutes,
            "min_video_minutes": min_video_minutes,
            "language": language,
            "max_videos": max_videos,
            "tolerance_percent": tolerance_percent,
            "allow_unknown_language": allow_unknown_language,
            "title": title,
            "seed_video_id": seed_video_id,
        }
        structured = {
            k: v for k, v in given.items() if v is not None
        }  # unset fields fall back to the request
        params = {"request": request, **structured}
        return run_tool(
            ctx,
            "plan_playlist",
            params,
            lambda: _plan_summary(playlist_planner.plan_playlist(ctx, request, **structured)),
        )
