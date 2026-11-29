"""The full catalogue: 13 tools, 6 resources and templates, 2 prompts (B8; IR-1, IR-6, IR-8)."""

# Owner: MS, Day 7

import pytest

pytestmark = pytest.mark.anyio

B8_TOOLS = {
    "resolve_input",
    "get_video_details",
    "get_channel_details",
    "search_videos",
    "find_similar_videos",
    "find_similar_channels",
    "recommend_videos",
    "analyse_engagement",
    "plan_playlist",
    "create_playlist",
    "analyse_playlist",
    "get_quota_status",
    "auth_status",
}
LOCAL_TOOLS = {"get_quota_status", "auth_status"}  # openWorldHint=False
VIDEO = "LA000000001"
CHANNEL = f"UCLA{1:020d}"
# One call per tool that returns videos or channels; its summary must link to youtube.com (IR-6).
RETURNS_VIDEOS_OR_CHANNELS = {
    "resolve_input": {"ref": VIDEO},
    "get_video_details": {"refs": [VIDEO]},
    "get_channel_details": {"ref": CHANNEL},
    "search_videos": {"query": "linear algebra"},
    "find_similar_videos": {"video_ref": VIDEO},
    "find_similar_channels": {"channel_ref": CHANNEL},
    "recommend_videos": {},
    "analyse_engagement": {},
    "plan_playlist": {"request": "1 hour of linear algebra"},
}


@pytest.mark.req("IR-1", "IR-8")
async def test_exactly_the_b8_tools(mcp_client):
    tools = (await mcp_client.list_tools()).tools
    assert {t.name for t in tools} == B8_TOOLS
    assert len(tools) == 13


@pytest.mark.req("IR-8", "NFR-SAFE-2")
async def test_only_create_playlist_is_destructive(mcp_client):
    for tool in (await mcp_client.list_tools()).tools:
        ann = tool.annotations
        assert ann is not None, tool.name
        if tool.name == "create_playlist":
            assert (ann.readOnlyHint, ann.destructiveHint, ann.idempotentHint) == (False, True, False)
            assert ann.openWorldHint is True
        else:
            assert (ann.readOnlyHint, ann.destructiveHint, ann.idempotentHint) == (True, False, True), (
                tool.name
            )
            assert ann.openWorldHint is (tool.name not in LOCAL_TOOLS), tool.name


@pytest.mark.req("IR-1")
async def test_every_tool_has_an_output_schema_and_a_description(mcp_client):
    for tool in (await mcp_client.list_tools()).tools:
        assert tool.outputSchema and "summary" in tool.outputSchema["properties"], tool.name
        assert tool.description and len(tool.description) > 40, tool.name


@pytest.mark.req("IR-1", "IR-7")
async def test_resources_templates_and_prompts(mcp_client):
    resources = {str(r.uri) for r in (await mcp_client.list_resources()).resources}
    templates = {t.uriTemplate for t in (await mcp_client.list_resource_templates()).resourceTemplates}
    assert resources == {
        "yvi://quota/status",
        "youtube://me/subscriptions",
        "youtube://me/playlists",
        "youtube://me/liked",
    }
    assert templates == {"youtube://video/{video_id}", "youtube://channel/{channel_id}"}
    assert len(resources) + len(templates) == 6
    prompts = {p.name for p in (await mcp_client.list_prompts()).prompts}
    assert prompts == {"build_playlist", "explain_similarity"}


@pytest.mark.req("IR-6")
@pytest.mark.parametrize(("name", "args"), RETURNS_VIDEOS_OR_CHANNELS.items())
async def test_summaries_link_to_youtube(mcp_client, name, args):
    result = await mcp_client.call_tool(name, args)
    assert result.isError is False, result.content
    summary = result.structuredContent["summary"]
    assert summary.startswith("Data from YouTube")
    assert "https://www.youtube.com/" in summary, name  # a real link, not only the attribution line
