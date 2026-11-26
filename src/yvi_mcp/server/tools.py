"""MCP tool registrations (docs/contracts.md B8; IR-1, IR-2, IR-6, IR-8, IR-9).

Only MS edits this file. Every tool validates its input from the type hints and ``Field`` constraints,
runs its service through ``runner.run_tool`` (quota estimate and guard, call context, logging, errors) and
returns a ``server.schemas`` model whose ``summary`` is built here with ``server.formatting``.
"""

# Owner: MS, Day 2 (lookup and quota tools Day 4)

from typing import Annotated, Literal

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from pydantic import Field

from yvi_mcp.server import formatting as fmt
from yvi_mcp.server.context import AppContext
from yvi_mcp.server.runner import run_tool
from yvi_mcp.server.schemas import (
    ChannelDetailsResult,
    QuotaStatus,
    ResolveResult,
    SearchResult,
    VideoDetailsResult,
)
from yvi_mcp.services import lookup, quota_status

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
