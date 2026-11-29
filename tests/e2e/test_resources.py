import json

import pytest
from mcp.shared.exceptions import McpError
from pydantic import AnyUrl

from yvi_mcp.server.schemas import ChannelView, QuotaStatus, VideoView

pytestmark = pytest.mark.anyio


@pytest.mark.req("IR-7")
async def test_resources_and_templates_are_listed(mcp_client):
    static = [str(r.uri) for r in (await mcp_client.list_resources()).resources]
    templates = {t.uriTemplate: t for t in (await mcp_client.list_resource_templates()).resourceTemplates}
    assert sorted(static) == [
        "youtube://me/liked",
        "youtube://me/playlists",
        "youtube://me/subscriptions",
        "yvi://quota/status",
    ]
    assert set(templates) == {"youtube://video/{video_id}", "youtube://channel/{channel_id}"}
    assert all(t.mimeType == "application/json" and t.description for t in templates.values())


@pytest.mark.req("IR-7", "FR-8.4")
async def test_read_video(mcp_client):
    result = await mcp_client.read_resource(AnyUrl("youtube://video/LA000000001"))
    content = result.contents[0]
    assert content.mimeType == "application/json"
    video = VideoView.model_validate_json(content.text)
    assert video.id == "LA000000001" and video.url == "https://www.youtube.com/watch?v=LA000000001"


@pytest.mark.req("IR-7")
async def test_read_channel(mcp_client):
    result = await mcp_client.read_resource(AnyUrl("youtube://channel/UCLA00000000000000000001"))
    channel = ChannelView.model_validate_json(result.contents[0].text)
    assert channel.id == "UCLA00000000000000000001" and channel.url.startswith("https://www.youtube.com/")


@pytest.mark.req("IR-7", "FR-7.6")
async def test_read_quota_status_after_a_video_read(mcp_client):
    await mcp_client.read_resource(AnyUrl("youtube://video/LA000000001"))
    result = await mcp_client.read_resource(AnyUrl("yvi://quota/status"))
    status = QuotaStatus.model_validate_json(result.contents[0].text)
    units = {b.name: b for b in status.buckets}["units"]
    assert units.used >= 1 and status.top_calls  # the video read was charged and attributed
    assert json.loads(result.contents[0].text)["model"] == "buckets"


@pytest.mark.req("IR-7", "IR-4")
@pytest.mark.parametrize(
    ("uri", "code"),
    [
        ("youtube://video/LA999999999", "NOT_FOUND"),
        ("youtube://video/bad!", "INVALID_INPUT"),
        ("youtube://channel/UCNOPE000000000000000000", "NOT_FOUND"),
    ],
)
async def test_errors_carry_the_error_text(mcp_client, uri, code):
    with pytest.raises(McpError) as caught:
        await mcp_client.read_resource(AnyUrl(uri))
    message = caught.value.error.message
    assert message.startswith(f"{code}: ") and "Next step:" in message
