import pytest

from yvi_mcp.server.context import build_context
from yvi_mcp.server.schemas import SimilarVideosResult
from yvi_mcp.services.similar_videos import find_similar_videos

pytestmark = pytest.mark.anyio


@pytest.mark.req("FR-1.1", "FR-1.6", "IR-1")
async def test_tool_output_matches_the_service(mcp_client, settings_fixture, tmp_path_factory):
    result = await mcp_client.call_tool("find_similar_videos", {"video_ref": "LA000000001", "max_results": 5})
    assert result.isError is False
    data = SimilarVideosResult.model_validate(result.structuredContent)

    other = settings_fixture.model_copy(update={"data_dir": tmp_path_factory.mktemp("service")})
    expected = find_similar_videos(build_context(other), "LA000000001", max_results=5)
    assert [i.video.id for i in data.items] == [i.video.id for i in expected.items]
    assert [i.score for i in data.items] == [i.score for i in expected.items]
    assert [i.reasons for i in data.items] == [i.reasons for i in expected.items]
    assert data.seed.id == "LA000000001" and data.candidates_considered == expected.candidates_considered
    assert all(i.reasons for i in data.items)  # every result is explained (FR-1.6)
    assert data.quota.search_calls <= 3 and data.quota.units <= 10  # within the B7 estimate


@pytest.mark.req("IR-2", "IR-6", "FR-1.6")
async def test_summary_is_a_ranked_table_with_why_column(mcp_client):
    result = await mcp_client.call_tool("find_similar_videos", {"video_ref": "LA000000001", "max_results": 3})
    summary = SimilarVideosResult.model_validate(result.structuredContent).summary
    assert summary.startswith("Data from YouTube")
    assert "| # | Title | Channel | Length | Published | Link | Why |" in summary
    rows = [line for line in summary.splitlines() if line.startswith(("| 1 ", "| 3 "))]
    assert len(rows) == 2 and all("https://www.youtube.com/watch?v=" in r for r in rows)


@pytest.mark.req("FR-1.8")
async def test_limited_metadata_warning_line(mcp_client):
    result = await mcp_client.call_tool("find_similar_videos", {"video_ref": "NOTAGS00001"})
    assert result.isError is False
    data = SimilarVideosResult.model_validate(result.structuredContent)
    assert data.limited_metadata is True
    assert "> ⚠ Limited seed metadata" in data.summary


@pytest.mark.req("FR-1.1", "IR-4")
@pytest.mark.parametrize(("ref", "code"), [("not a video!", "INVALID_INPUT"), ("LA999999999", "NOT_FOUND")])
async def test_bad_ref_is_an_error(mcp_client, ref, code):
    result = await mcp_client.call_tool("find_similar_videos", {"video_ref": ref})
    assert result.isError is True
    assert result.content[0].text.startswith(f"{code}: ")
    assert "Next step:" in result.content[0].text


@pytest.mark.req("IR-8", "IR-1")
async def test_listed_with_schema_and_read_only_annotations(mcp_client):
    tools = {t.name: t for t in (await mcp_client.list_tools()).tools}
    tool = tools["find_similar_videos"]
    assert tool.outputSchema is not None
    assert tool.annotations.readOnlyHint is True and tool.annotations.openWorldHint is True
    props = tool.inputSchema["properties"]
    assert {"video_ref", "max_results", "exclude_channel_ids", "same_channel_allowed"} <= set(props)


@pytest.mark.req("FR-1.1", "NFR-SEC-3", "IR-4")
@pytest.mark.parametrize(
    "bad", ["UCLA0000000000000000001", "la_channel1", "@la_channel1", "UC" + "x" * 23, ""]
)
async def test_malformed_excluded_channel_id_is_invalid_input(mcp_client, bad):
    """A typo in exclude_channel_ids must fail loudly; otherwise it silently excludes nothing."""
    result = await mcp_client.call_tool(
        "find_similar_videos", {"video_ref": "LA000000001", "exclude_channel_ids": [f"UCLA{1:020d}", bad]}
    )
    assert result.isError is True
    text = result.content[0].text
    assert text.startswith("INVALID_INPUT: ") and "exclude_channel_ids" in text


@pytest.mark.req("FR-1.1", "FR-1.4")
async def test_valid_excluded_channel_is_left_out(mcp_client):
    channel = f"UCLA{1:020d}"
    result = await mcp_client.call_tool(
        "find_similar_videos",
        {"video_ref": "LA000000001", "exclude_channel_ids": [channel], "max_results": 10},
    )
    assert result.isError is False, result.content
    items = result.structuredContent["items"]
    assert items and all(item["video"]["channel_id"] != channel for item in items)
