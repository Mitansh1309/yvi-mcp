import pytest

from yvi_mcp.server.schemas import ChannelDetailsResult, ResolveResult, SearchResult, VideoDetailsResult

pytestmark = pytest.mark.anyio

LOOKUP_TOOLS = {
    "resolve_input",
    "get_video_details",
    "get_channel_details",
    "search_videos",
    "get_quota_status",
}


@pytest.mark.req("IR-1", "IR-8")
async def test_five_tools_listed_with_schemas_and_annotations(mcp_client):
    tools = {t.name: t for t in (await mcp_client.list_tools()).tools}
    assert LOOKUP_TOOLS <= set(tools)
    for name in LOOKUP_TOOLS:
        tool = tools[name]
        assert tool.outputSchema is not None and tool.description
        assert tool.annotations.readOnlyHint is True and tool.annotations.destructiveHint is False
    assert tools["get_quota_status"].annotations.openWorldHint is False
    assert tools["search_videos"].annotations.openWorldHint is True
    assert tools["get_video_details"].inputSchema["properties"]["refs"]["maxItems"] == 50


@pytest.mark.req("FR-8.4", "FR-8.5", "IR-1", "IR-6")
async def test_video_details_with_per_item_errors(mcp_client):
    result = await mcp_client.call_tool(
        "get_video_details", {"refs": ["LA000000001", "https://youtu.be/LA000000002", "LA999999999"]}
    )
    assert result.isError is False
    data = VideoDetailsResult.model_validate(result.structuredContent)
    assert [v.id for v in data.videos] == ["LA000000001", "LA000000002"]
    assert [(e.ref, e.code) for e in data.errors] == [("LA999999999", "NOT_FOUND")]
    assert data.videos[0].category_name and data.videos[0].url.startswith("https://www.youtube.com/watch")
    summary = data.summary
    assert summary.startswith("Data from YouTube")
    assert summary.count("youtube.com/watch") == 2
    assert "LA999999999" in summary and "NOT_FOUND" in summary
    assert data.quota.units >= 1  # filled by the runner from the ledger


@pytest.mark.req("FR-8.5", "FR-8.3")
async def test_gate_case_one_video_two_errors(mcp_client):
    """Day 4 gate: ["LA000000001", "PRIVATE0001", "bad"] gives 1 video and 2 item errors."""
    result = await mcp_client.call_tool("get_video_details", {"refs": ["LA000000001", "PRIVATE0001", "bad"]})
    data = VideoDetailsResult.model_validate(result.structuredContent)
    assert len(data.videos) == 1
    assert sorted(e.code for e in data.errors) == ["INVALID_INPUT", "NOT_FOUND"]


@pytest.mark.req("FR-8.2", "IR-1")
async def test_handle_resolves_and_channel_details(mcp_client):
    resolved = ResolveResult.model_validate(
        (
            await mcp_client.call_tool("resolve_input", {"ref": "https://www.youtube.com/@la_channel1"})
        ).structuredContent
    )
    assert resolved.kind == "channel" and resolved.via == "handle" and resolved.id.startswith("UCLA")

    result = await mcp_client.call_tool("get_channel_details", {"ref": "@la_channel1", "recent_uploads": 3})
    assert result.isError is False
    data = ChannelDetailsResult.model_validate(result.structuredContent)
    assert data.channel.id == resolved.id and len(data.recent_uploads) <= 3
    assert "youtube.com/channel/" in data.summary and "Recent uploads" in data.summary


@pytest.mark.req("FR-8", "FR-5.4", "IR-2", "IR-6")
async def test_search_with_filters_gives_ranked_table(mcp_client):
    result = await mcp_client.call_tool(
        "search_videos",
        {"query": "linear algebra", "max_results": 5, "max_duration_minutes": 20, "language": "en"},
    )
    assert result.isError is False
    data = SearchResult.model_validate(result.structuredContent)
    assert 1 <= len(data.items) <= 5
    assert all(item.video.duration_s <= 20 * 60 for item in data.items)
    assert [item.rank for item in data.items] == list(range(1, len(data.items) + 1))
    assert "| # | Title | Channel | Length | Published | Link | Why |" in data.summary
    assert data.quota.search_calls == 1


@pytest.mark.req("FR-8.3", "IR-9", "IR-4")
@pytest.mark.parametrize(
    ("tool", "args", "start"),
    [
        ("resolve_input", {"ref": "ftp://x"}, "INVALID_INPUT: "),
        ("get_channel_details", {"ref": "LA000000001"}, "INVALID_INPUT: "),
        ("get_channel_details", {"ref": "@doesnotexist"}, "NOT_FOUND: "),
        ("get_video_details", {"refs": []}, "INVALID_INPUT: refs: "),
        ("search_videos", {"query": "x", "language": "Klingon"}, "INVALID_INPUT: language"),
        ("search_videos", {"query": "x", "published_after": "yesterday"}, "INVALID_INPUT: published_after"),
    ],
)
async def test_error_paths(mcp_client, tool, args, start):
    result = await mcp_client.call_tool(tool, args)
    assert result.isError is True
    assert result.content[0].text.startswith(start)
    assert "Next step:" in result.content[0].text


@pytest.mark.req("FR-8.3", "TQ-6")
async def test_invalid_input_spends_no_quota(mcp_client, mcp_app):
    await mcp_client.call_tool("resolve_input", {"ref": "not a url"})
    await mcp_client.call_tool("get_video_details", {"refs": ["bad"]})
    assert mcp_app.yvi_context.ledger.usage() == {"units": 0, "search": 0}
