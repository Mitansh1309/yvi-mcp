"""Shape parity: the simulated API returns the fields the provider reads, like the real API (IR-10, TQ-5).

``ApiYouTubeProvider`` maps ``videos.list`` and ``channels.list`` items with ``video_from_json`` and
``channel_from_json``. If the real API and the fixture disagree on a key those functions read, fixture tests
pass while live mode breaks (or the other way round). The same provider calls run against both transports;
a recording transport keeps the raw items. The live test uses 2 units.
"""

# Owner: PK, Day 7

import pytest

from yvi_mcp.config import Settings
from yvi_mcp.providers.base import ApiCall
from yvi_mcp.runtime import CallInfo, current_call
from yvi_mcp.server.context import build_context, fixture_transport
from yvi_mcp.transports.live import LiveTransport

FIXTURE_VIDEO = "LA000000001"
FIXTURE_CHANNEL = f"UCLA{1:020d}"
LIVE_CHANNEL = "UCBR8-60-B28hp2BmDPdntcQ"  # @YouTube

# Keys video_from_json / channel_from_json read that every public item has.
VIDEO_REQUIRED = [
    "id",
    "snippet.title",
    "snippet.description",
    "snippet.channelId",
    "snippet.channelTitle",
    "snippet.publishedAt",
    "snippet.categoryId",
    "snippet.liveBroadcastContent",
    "contentDetails.duration",
    "statistics.viewCount",
    "status.privacyStatus",
    "status.embeddable",
]
CHANNEL_REQUIRED = [
    "id",
    "snippet.title",
    "snippet.description",
    "snippet.publishedAt",
    "statistics.videoCount",
    "statistics.hiddenSubscriberCount",
    "contentDetails.relatedPlaylists.uploads",
]
# Keys the mapping reads when present. The real API leaves some out per item (no tags, hidden likes).
VIDEO_OPTIONAL = [
    "snippet.tags",
    "snippet.defaultLanguage",
    "snippet.defaultAudioLanguage",
    "statistics.likeCount",
    "statistics.commentCount",
    "topicDetails.topicCategories",
]
CHANNEL_OPTIONAL = [
    "snippet.customUrl",
    "snippet.country",
    "snippet.defaultLanguage",
    "statistics.subscriberCount",
    "brandingSettings.channel.keywords",
    "topicDetails.topicCategories",
]


class RecordingTransport:
    """Passes calls through and keeps each response by API method."""

    def __init__(self, inner):
        self.inner = inner
        self.responses: dict[str, list[dict]] = {}

    def send(self, call: ApiCall) -> dict:
        data = self.inner.send(call)
        self.responses.setdefault(call.api_method, []).append(data)
        return data


def _has(item: dict, path: str) -> bool:
    node = item
    for part in path.split("."):
        if not isinstance(node, dict) or part not in node:
            return False
        node = node[part]
    return True


def _items(transport: RecordingTransport, method: str) -> list[dict]:
    return [item for data in transport.responses.get(method, []) for item in data.get("items") or []]


def _shapes(settings: Settings, base, video_id: str, channel_id: str) -> tuple[dict, dict]:
    recorder = RecordingTransport(base)
    ctx = build_context(settings, base_transport=recorder)
    token = current_call.set(CallInfo(tool_name="shape_parity", fresh=True))  # skip cache reads
    try:
        assert ctx.provider.videos([video_id]) and ctx.provider.channels([channel_id])
    finally:
        current_call.reset(token)
    [video] = _items(recorder, "videos.list")
    [channel] = _items(recorder, "channels.list")
    return video, channel


def _missing(item: dict, paths: list[str]) -> list[str]:
    return [path for path in paths if not _has(item, path)]


@pytest.fixture
def fixture_shapes(settings_fixture):
    return _shapes(settings_fixture, fixture_transport(settings_fixture), FIXTURE_VIDEO, FIXTURE_CHANNEL)


@pytest.mark.req("IR-10")
def test_fixture_items_have_every_required_key(fixture_shapes):
    """Runs without a key, so CI catches fixture drift on every PR."""
    video, channel = fixture_shapes
    assert _missing(video, VIDEO_REQUIRED) == []
    assert _missing(channel, CHANNEL_REQUIRED) == []


@pytest.mark.live
@pytest.mark.req("IR-10", "TQ-5")
def test_live_and_fixture_shapes_match(live_settings, fixture_shapes):
    live_video, live_channel = _shapes(
        live_settings, LiveTransport(live_settings), live_settings.live_video_id, LIVE_CHANNEL
    )
    fixture_video, fixture_channel = fixture_shapes

    assert _missing(live_video, VIDEO_REQUIRED) == [], "the real API no longer returns a key we map"
    assert _missing(live_channel, CHANNEL_REQUIRED) == [], "the real API no longer returns a key we map"
    # Every optional key the real items carry, the fixture must carry too, or fixture tests never see it.
    live_extra = [p for p in VIDEO_OPTIONAL if _has(live_video, p)]
    assert _missing(fixture_video, live_extra) == []
    live_extra = [p for p in CHANNEL_OPTIONAL if _has(live_channel, p)]
    assert _missing(fixture_channel, live_extra) == []
    # Same JSON types for the shared keys (e.g. counts are strings in the real API).
    for live_item, fixture_item, paths in (
        (live_video, fixture_video, VIDEO_REQUIRED),
        (live_channel, fixture_channel, CHANNEL_REQUIRED),
    ):
        for path in paths:
            assert type(_get(live_item, path)) is type(_get(fixture_item, path)), path


def _get(item: dict, path: str):
    for part in path.split("."):
        item = item[part]
    return item
