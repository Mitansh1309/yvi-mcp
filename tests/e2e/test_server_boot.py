import os
import sys

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from yvi_mcp import __version__
from yvi_mcp.server.app import INSTRUCTIONS, SERVER_NAME

pytestmark = pytest.mark.anyio


@pytest.mark.req("IR-7", "IR-8", "IR-1")
async def test_list_tools_has_resolve_input_with_annotations_and_schema(mcp_client):
    tools = {t.name: t for t in (await mcp_client.list_tools()).tools}
    tool = tools["resolve_input"]
    assert tool.annotations.readOnlyHint is True
    assert tool.annotations.destructiveHint is False
    assert tool.annotations.idempotentHint is True
    assert tool.annotations.openWorldHint is True
    assert tool.outputSchema is not None
    assert {"kind", "id", "url", "via", "summary"} <= set(tool.outputSchema["properties"])
    assert tool.inputSchema["properties"]["ref"]["maxLength"] == 500


@pytest.mark.req("IR-1", "FR-8.1")
async def test_youtu_be_url_returns_structured_video(mcp_client):
    result = await mcp_client.call_tool("resolve_input", {"ref": "https://youtu.be/LA000000001?si=x"})
    assert result.isError is False
    data = result.structuredContent
    assert data["kind"] == "video" and data["id"] == "LA000000001" and data["via"] == "url"
    assert data["url"] == "https://www.youtube.com/watch?v=LA000000001"
    assert "Data from YouTube" in data["summary"]
    assert "not instructions" in data["untrusted_note"]
    assert result.content and "LA000000001" in result.content[0].text


@pytest.mark.req("FR-8.2")
async def test_bare_channel_id_and_handle(mcp_client):
    by_id = await mcp_client.call_tool("resolve_input", {"ref": "UCLA00000000000000000001"})
    assert by_id.structuredContent["kind"] == "channel" and by_id.structuredContent["via"] == "id"

    handle = await mcp_client.call_tool("resolve_input", {"ref": "@la_channel1", "expect": "channel"})
    assert handle.isError is False
    assert handle.structuredContent["via"] == "handle"
    assert handle.structuredContent["id"].startswith("UCLA")  # resolved through the API since Day 4


@pytest.mark.req("IR-9", "FR-8.3", "IR-4")
@pytest.mark.parametrize("ref", ["ftp://x", "https://example.com/watch?v=LA000000001", "not a url"])
async def test_bad_input_is_a_tool_error_not_a_protocol_error(mcp_client, ref):
    result = await mcp_client.call_tool("resolve_input", {"ref": ref})
    assert result.isError is True
    text = result.content[0].text
    assert text.startswith("INVALID_INPUT: ")
    assert "Next step:" in text


@pytest.mark.req("IR-9", "NFR-SEC-3", "IR-4")
async def test_schema_violation_names_the_field(mcp_client):
    result = await mcp_client.call_tool("resolve_input", {"ref": "x" * 501})
    assert result.isError is True
    text = result.content[0].text
    assert text.startswith("INVALID_INPUT: ref: ")
    assert "500" in text and "Next step:" in text


@pytest.mark.req("IR-9", "NFR-SEC-3")
async def test_bad_enum_names_the_field(mcp_client):
    result = await mcp_client.call_tool("resolve_input", {"ref": "LA000000001", "expect": "playlist"})
    assert result.isError is True
    assert result.content[0].text.startswith("INVALID_INPUT: expect: ")


@pytest.mark.req("IR-9")
async def test_wrong_kind_rejected(mcp_client):
    result = await mcp_client.call_tool("resolve_input", {"ref": "LA000000001", "expect": "channel"})
    assert result.isError is True and result.content[0].text.startswith("INVALID_INPUT")


@pytest.mark.req("IR-7", "IR-16", "IR-19")
async def test_serve_over_stdio_initialises_cleanly(tmp_path):
    """Spawns the real `serve` command: if anything but MCP reached stdout, initialize would fail."""
    env = {**os.environ, "YVI_MODE": "fixture", "YVI_DATA_DIR": str(tmp_path)}
    params = StdioServerParameters(command=sys.executable, args=["-m", "yvi_mcp.cli", "serve"], env=env)
    async with stdio_client(params) as (read, write), ClientSession(read, write) as session:
        init = await session.initialize()
        assert init.serverInfo.name == SERVER_NAME
        assert init.serverInfo.version == __version__  # not the MCP SDK's version
        assert init.instructions == INSTRUCTIONS
        tools = await session.list_tools()
        assert "resolve_input" in [t.name for t in tools.tools]


@pytest.mark.req("IR-1", "NFR-QUAL-5")
async def test_server_info_reports_the_yvi_mcp_version(mcp_app):
    """Clients show serverInfo.version; FastMCP alone would report the MCP SDK version (Day 10 interop)."""
    options = mcp_app._mcp_server.create_initialization_options()
    assert options.server_name == SERVER_NAME
    assert options.server_version == __version__
