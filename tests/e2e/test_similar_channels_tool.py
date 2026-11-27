import pytest

from yvi_mcp.server.context import build_context
from yvi_mcp.server.schemas import SimilarChannelsResult
from yvi_mcp.services.similar_channels import find_similar_channels

pytestmark = pytest.mark.anyio


@pytest.mark.req("FR-2.1", "FR-2.6", "IR-2")
async def test_tool_matches_the_service_with_a_why_column(mcp_client, settings_fixture, tmp_path_factory):
    result = await mcp_client.call_tool(
        "find_similar_channels", {"channel_ref": "@la_channel1", "max_results": 3}
    )
    assert result.isError is False
    data = SimilarChannelsResult.model_validate(result.structuredContent)
    other = settings_fixture.model_copy(update={"data_dir": tmp_path_factory.mktemp("service")})
    expected = find_similar_channels(build_context(other), "@la_channel1", max_results=3)
    assert [(i.channel.id, i.score) for i in data.items] == [(i.channel.id, i.score) for i in expected.items]
    assert all(i.reasons for i in data.items)
    assert data.summary.startswith("Data from YouTube")
    assert "| # | Channel | Subscribers | Videos | Link | Why |" in data.summary
    assert data.quota.search_calls <= 3


@pytest.mark.req("FR-2.1", "IR-4")
@pytest.mark.parametrize(("ref", "code"), [("@doesnotexist", "NOT_FOUND"), ("LA000000001", "INVALID_INPUT")])
async def test_bad_channel_ref_is_an_error(mcp_client, ref, code):
    result = await mcp_client.call_tool("find_similar_channels", {"channel_ref": ref})
    assert result.isError is True and result.content[0].text.startswith(f"{code}: ")


@pytest.mark.req("IR-8")
async def test_listed_read_only_with_limits(mcp_client):
    tools = {t.name: t for t in (await mcp_client.list_tools()).tools}
    tool = tools["find_similar_channels"]
    assert tool.annotations.readOnlyHint is True and tool.outputSchema is not None
    assert tool.inputSchema["properties"]["max_results"]["maximum"] == 25
    assert "never by subscriber count" in tool.description
