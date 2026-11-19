"""MCP tool registrations (docs/contracts.md B8; IR-1, IR-8, IR-9).

Only MS edits this file. Each tool validates its input (FastMCP does this from the type hints and
``Field`` constraints), calls a service, and returns a ``server.schemas`` model so the client gets both
structured content and a text summary. From Day 3 every body goes through ``server/runner.run_tool``.
"""

# Owner: MS, Day 2

from typing import Annotated, Literal

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from yvi_mcp.config import Settings
from yvi_mcp.errors import YviError
from yvi_mcp.parsing.urls import parse_ref
from yvi_mcp.server.schemas import ResolveResult

# IR-8: every tool except create_playlist is read-only, non-destructive, idempotent, open-world.
READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=True)
READ_ONLY_LOCAL = ToolAnnotations(
    readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False
)
DESTRUCTIVE = ToolAnnotations(
    readOnlyHint=False, destructiveHint=True, idempotentHint=False, openWorldHint=True
)

ATTRIBUTION = "Data from YouTube; links open youtube.com."
LOOKUP_PENDING = "handle resolution arrives Day 4"


def _resolve_input(ref: str, expect: Literal["video", "channel"] | None) -> ResolveResult:
    """Day 2: parse only. Handles, usernames and /c/ names are resolved with the API from Day 4."""
    parsed = parse_ref(ref, expect)
    is_bare = ref.strip() == parsed.value
    if parsed.form == "video_id":
        url = f"https://www.youtube.com/watch?v={parsed.value}"
        result = ResolveResult(kind="video", id=parsed.value, url=url, via="id" if is_bare else "url")
    elif parsed.form == "channel_id":
        url = f"https://www.youtube.com/channel/{parsed.value}"
        result = ResolveResult(kind="channel", id=parsed.value, url=url, via="id" if is_bare else "url")
    else:
        via = {"handle": "handle", "username": "username", "custom": "custom_search"}[parsed.form]
        result = ResolveResult(kind="channel", id=None, url=None, via=via, warnings=[LOOKUP_PENDING])

    if result.id:
        result.summary = f"{ATTRIBUTION}\n\nResolved {result.kind} `{result.id}`: {result.url}"
    else:
        result.summary = (
            f"{ATTRIBUTION}\n\nRecognised a channel {parsed.form} `{parsed.value}` ({LOOKUP_PENDING})."
        )
    return result


def register(mcp: FastMCP, settings: Settings) -> None:
    """Register every tool on ``mcp``."""

    @mcp.tool(
        name="resolve_input",
        description=(
            "Turn a YouTube video or channel URL, @handle or ID into a canonical ID and link. "
            "Use this before other tools when the user pastes a link. Costs no quota for URLs and IDs."
        ),
        annotations=READ_ONLY,
    )
    def resolve_input(
        ref: Annotated[
            str, Field(max_length=500, description="A YouTube URL, @handle, video ID or channel ID")
        ],
        expect: Annotated[
            Literal["video", "channel"] | None,
            Field(description="Reject the input unless it is this kind"),
        ] = None,
    ) -> ResolveResult:
        try:
            return _resolve_input(ref, expect)
        except YviError as err:  # IR-9: a tool error the client can fix, not a protocol error
            raise ToolError(str(err)) from err
