"""MCP prompts: guided starting points for common tasks (docs/contracts.md B8; IR-7).

- ``build_playlist(topic, hours)`` collects the playlist constraints, then has the assistant preview with
  ``plan_playlist`` before anything is created.
- ``explain_similarity(video_ref)`` runs ``find_similar_videos`` and explains the ``reasons`` column.
"""

# Owner: MS, Day 5

from __future__ import annotations

from typing import Annotated

from mcp.server.fastmcp import FastMCP
from pydantic import Field


def build_playlist_text(topic: str, hours: float = 1.0) -> str:
    return (
        f'I want a YouTube playlist about "{topic}", about {hours:g} hour(s) long.\n\n'
        "Before planning, check these with me and ask for anything I have not said:\n"
        f"1. Topic: {topic}\n"
        f"2. Total duration: {hours:g} hour(s)\n"
        "3. Maximum length of any one video\n"
        "4. Language of the videos\n"
        "5. Privacy of the playlist: private (default), unlisted or public\n\n"
        "Then call `plan_playlist` with these constraints and show me the full preview: every video, "
        "the total time, each constraint check and the estimated quota cost. Do not call "
        "`create_playlist` until I have seen the preview and clearly said yes."
    )


def explain_similarity_text(video_ref: str) -> str:
    return (
        f"Find videos similar to {video_ref}. Call `find_similar_videos` with "
        f"video_ref={video_ref!r} and show the ranked table with its links. Then, for the top results, "
        'explain in plain words what the "Why" (`reasons`) column means: which shared topics, title words, '
        "tags, category, language, length or recency made each video match. Ranking never uses views or "
        "likes; say so if I ask about popularity."
    )


def register(mcp: FastMCP) -> None:
    """Register the prompts on ``mcp``."""

    @mcp.prompt(
        name="build_playlist",
        title="Build a playlist",
        description="Plan a YouTube playlist on a topic and length, preview it, create it only on a yes.",
    )
    def build_playlist(
        topic: Annotated[str, Field(min_length=1, max_length=200, description="What the playlist is about")],
        hours: Annotated[float, Field(gt=0, le=10, description="Total length in hours")] = 1.0,
    ) -> str:
        return build_playlist_text(topic, hours)

    @mcp.prompt(
        name="explain_similarity",
        title="Explain similar videos",
        description="Find videos similar to one video and explain why each one matched.",
    )
    def explain_similarity(
        video_ref: Annotated[str, Field(min_length=1, max_length=500, description="Video URL or ID")],
    ) -> str:
        return explain_similarity_text(video_ref)
