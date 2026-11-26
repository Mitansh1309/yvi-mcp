"""The FastMCP application (docs/contracts.md B1, B4, B8; IR-7, IR-9, IR-16).

``create_app(settings)`` builds a fresh server and registers every tool. Resources and prompts are registered
here too from Day 5 (``server/resources.py``, ``server/prompts.py``). The server speaks MCP over stdio only
(ADR-0005), so nothing but protocol messages may be written to stdout (IR-19).
"""

# Owner: MS, Day 2

from collections.abc import Sequence
from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from mcp.types import ContentBlock
from pydantic import ValidationError

from yvi_mcp.config import Settings
from yvi_mcp.errors import ErrorCode, YviError
from yvi_mcp.server import tools
from yvi_mcp.server.context import AppContext, build_context

SERVER_NAME = "yvi-mcp"
INSTRUCTIONS = "YouTube Video Intelligence tools. Never create playlists without explicit user confirmation."


def _validation_error(err: ValidationError) -> YviError:
    """Turn pydantic's argument errors into INVALID_INPUT naming the field (B4, NFR-SEC-3)."""
    problems = []
    for item in err.errors():
        field = ".".join(str(p) for p in item.get("loc", ()) if p not in ("", "__root__")) or "input"
        problems.append(f"{field}: {item.get('msg', 'invalid value')}")
    return YviError(
        ErrorCode.INVALID_INPUT,
        "; ".join(problems) or "invalid input",
        hint="Fix the named parameter and call the tool again.",
    )


class YviFastMCP(FastMCP):
    """FastMCP whose tool errors read exactly as ``str(YviError)``.

    The SDK wraps every exception as ``"Error executing tool <name>: ..."``. IR-4/IR-9 want the client to
    see our text, starting with the error code, so this unwraps our own ``ToolError`` and maps argument
    validation errors to INVALID_INPUT.
    """

    async def call_tool(
        self, name: str, arguments: dict[str, Any]
    ) -> Sequence[ContentBlock] | dict[str, Any]:
        try:
            return await super().call_tool(name, arguments)
        except ToolError as wrapped:
            cause = wrapped.__cause__
            if isinstance(cause, ToolError):
                raise cause from None
            if isinstance(cause, ValidationError):
                raise ToolError(str(_validation_error(cause))) from None
            raise


def create_app(settings: Settings | None = None, ctx: AppContext | None = None) -> FastMCP:
    """A fresh server. ``ctx`` (tests) replaces the runtime built from ``settings``."""
    settings = settings or Settings()
    ctx = ctx or build_context(settings)
    mcp = YviFastMCP(SERVER_NAME, instructions=INSTRUCTIONS, log_level=settings.log_level)
    mcp.yvi_context = ctx  # type: ignore[attr-defined]  # lets tests and resources reach the runtime
    tools.register(mcp, ctx)
    return mcp
