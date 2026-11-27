"""MCP resources: read-only JSON views (docs/contracts.md B8; IR-7).

- ``youtube://video/{video_id}`` → ``VideoView``
- ``youtube://channel/{channel_id}`` → ``ChannelView``
- ``yvi://quota/status`` → ``QuotaStatus``
- ``youtube://me/subscriptions``, ``youtube://me/playlists``, ``youtube://me/liked`` → the first 50 items
  of the signed-in user's own data (``services/me.py``); ``AUTH_REQUIRED`` if not signed in.

Each read goes through ``run_tool`` under the matching tool's name, so it is estimated, guarded, cached,
recorded and logged exactly like that tool. Errors surface as MCP resource errors whose text is the B4 error
text (``YviFastMCP.read_resource`` unwraps them).
"""

# Owner: MS, Day 5 (me resources Day 6)

from __future__ import annotations

import json

from mcp.server.fastmcp import FastMCP

from yvi_mcp.errors import ErrorCode, YviError
from yvi_mcp.server import formatting as fmt
from yvi_mcp.server.context import AppContext
from yvi_mcp.server.runner import run_tool
from yvi_mcp.services import lookup, me, quota_status

JSON = "application/json"


def video_json(ctx: AppContext, video_id: str) -> str:
    result = run_tool(
        ctx,
        "get_video_details",
        {"refs": [video_id]},
        lambda: lookup.get_video_details(ctx, [video_id]),
    )
    if not result.videos:
        err = result.errors[0]
        raise YviError(ErrorCode(err.code), err.message, hint="Check the video ID or URL.")
    return result.videos[0].model_dump_json()


def channel_json(ctx: AppContext, channel_id: str) -> str:
    result = run_tool(
        ctx,
        "get_channel_details",
        {"ref": channel_id, "recent_uploads": 0},
        lambda: lookup.get_channel_details(ctx, channel_id, recent_uploads=0),
    )
    return result.channel.model_dump_json()


def quota_json(ctx: AppContext) -> str:
    def build():
        status = quota_status.get_quota_status(ctx)
        status.summary = fmt.quota_summary(status)
        return status

    return run_tool(ctx, "get_quota_status", {}, build).model_dump_json()


ME_ITEMS = 50  # B8: first 50 items of each


def me_json(ctx: AppContext, read) -> str:
    """The user's own data as a JSON list. Reads at most a few units, recorded in the ledger as usual."""
    return json.dumps([item.model_dump(mode="json") for item in read(ctx, ME_ITEMS)])


def register(mcp: FastMCP, ctx: AppContext) -> None:
    """Register the resources on ``mcp``."""

    @mcp.resource(
        "youtube://video/{video_id}",
        name="video",
        title="YouTube video",
        description="Metadata for one YouTube video (title, channel, length, tags, chapters, statistics).",
        mime_type=JSON,
    )
    def video(video_id: str) -> str:
        return video_json(ctx, video_id)

    @mcp.resource(
        "youtube://channel/{channel_id}",
        name="channel",
        title="YouTube channel",
        description="Metadata for one YouTube channel (title, handle, subscribers, video count).",
        mime_type=JSON,
    )
    def channel(channel_id: str) -> str:
        return channel_json(ctx, channel_id)

    @mcp.resource(
        "yvi://quota/status",
        name="quota_status",
        title="Quota status",
        description="Today's YouTube API quota: used, remaining and reserved per bucket, and the reset time.",
        mime_type=JSON,
    )
    def quota() -> str:
        return quota_json(ctx)

    @mcp.resource(
        "youtube://me/subscriptions",
        name="my_subscriptions",
        title="My subscriptions",
        description="Channels you subscribe to (first 50). Needs sign-in.",
        mime_type=JSON,
    )
    def my_subscriptions() -> str:
        return me_json(ctx, me.my_subscriptions)

    @mcp.resource(
        "youtube://me/playlists",
        name="my_playlists",
        title="My playlists",
        description="Your own YouTube playlists (first 50, at most 20 are read). Needs sign-in.",
        mime_type=JSON,
    )
    def my_playlists() -> str:
        return me_json(ctx, me.my_playlists)

    @mcp.resource(
        "youtube://me/liked",
        name="my_liked",
        title="My liked videos",
        description="Videos you liked, most recent first (first 50). Needs sign-in.",
        mime_type=JSON,
    )
    def my_liked() -> str:
        return me_json(ctx, me.my_liked)
