"""The FastMCP application (docs/contracts.md B1, B4, B8; IR-7, IR-9, IR-16).

``create_app(settings)`` builds a fresh server and registers every tool, resource (``server/resources.py``)
and prompt (``server/prompts.py``). The server speaks MCP over stdio only
(ADR-0005), so nothing but protocol messages may be written to stdout (IR-19).
"""

# Owner: MS, Day 2

from collections.abc import Iterable, Sequence
from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ResourceError, ToolError
from mcp.server.lowlevel.helper_types import ReadResourceContents
from mcp.types import ContentBlock
from pydantic import AnyUrl, ValidationError

from yvi_mcp import __version__
from yvi_mcp.config import Settings
from yvi_mcp.errors import ErrorCode, YviError
from yvi_mcp.server import prompts, resources, tools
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


def _error_text(exc: BaseException) -> str | None:
    """The B4 text of the first ``ToolError``/``YviError`` in ``exc``'s cause/context chain, if any."""
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        if isinstance(current, (ToolError, YviError)):
            return str(current)
        current = current.__cause__ or current.__context__
    return None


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

    async def read_resource(self, uri: AnyUrl | str) -> Iterable[ReadResourceContents]:
        """Resource errors carry our B4 text instead of the SDK's "Error creating resource ..." wrapper."""
        try:
            return await super().read_resource(uri)
        except Exception as exc:
            text = _error_text(exc)
            if text is None:
                raise
            raise ResourceError(text) from None


def create_app(settings: Settings | None = None, ctx: AppContext | None = None) -> FastMCP:
    """A fresh server. ``ctx`` (tests) replaces the runtime built from ``settings``."""
    settings = settings or Settings()
    ctx = ctx or build_context(settings)
    mcp = YviFastMCP(SERVER_NAME, instructions=INSTRUCTIONS, log_level=settings.log_level)
    # FastMCP takes no version, so the low-level server would report the MCP SDK's own version in
    # serverInfo (seen as "1.30.0" in the Day 10 interop handshakes). Report ours instead.
    mcp._mcp_server.version = __version__
    mcp.yvi_context = ctx  # type: ignore[attr-defined]  # lets tests and resources reach the runtime
    tools.register(mcp, ctx)
    resources.register(mcp, ctx)
    prompts.register(mcp)
    return mcp
