from datetime import UTC, datetime

import pytest

from yvi_mcp.models import Channel, Chapter, Video
from yvi_mcp.server import schemas
from yvi_mcp.server.schemas import (
    ALL_RESULT_MODELS,
    UNTRUSTED_NOTE,
    ChannelView,
    QuotaUsage,
    ToolResult,
    VideoView,
)

PUBLISHED = datetime(2024, 5, 1, 12, 0, tzinfo=UTC)


def video(**kw) -> Video:
    data = dict(
        id="LA000000001",
        title="Eigenvalues",
        channel_id="UCLA00000000000000000001",
        channel_title="LA 1",
        published_at=PUBLISHED,
        duration_s=3723,
        category_id="27",
        description="x" * 50,
    )
    data.update(kw)
    return Video(**data)


@pytest.mark.req("IR-1")
def test_thirteen_result_models_all_extend_tool_result():
    assert len(ALL_RESULT_MODELS) == 13
    assert all(issubclass(m, ToolResult) for m in ALL_RESULT_MODELS)
    # every *Result / *Status / *Analysis class defined in the module is listed
    defined = {
        obj
        for name, obj in vars(schemas).items()
        if isinstance(obj, type) and issubclass(obj, ToolResult) and obj is not ToolResult
    }
    assert defined == set(ALL_RESULT_MODELS)


@pytest.mark.req("IR-1")
@pytest.mark.parametrize("model", ALL_RESULT_MODELS, ids=lambda m: m.__name__)
def test_json_schema_generation_works(model):
    schema = model.model_json_schema()
    assert schema["type"] == "object"
    for field in ("summary", "warnings", "quota", "untrusted_note"):
        assert field in schema["properties"]


@pytest.mark.req("IR-1", "NFR-SEC-4")
def test_tool_result_defaults():
    r = ToolResult()
    assert r.summary == "" and r.warnings == []
    assert r.quota == QuotaUsage(units=0, search_calls=0, cache_hits=0)
    assert r.untrusted_note == UNTRUSTED_NOTE
    assert "not instructions" in UNTRUSTED_NOTE
    assert ToolResult().warnings is not ToolResult().warnings


@pytest.mark.req("FR-8.4", "IR-2")
def test_video_view_from_video():
    view = VideoView.from_video(
        video(),
        description_chars=10,
        category_name="Education",
        chapters=[Chapter(start_s=0, title="Intro")],
    )
    assert view.url == "https://www.youtube.com/watch?v=LA000000001"
    assert view.duration_hms == "1:02:03"
    assert view.description == "x" * 10
    assert view.category_name == "Education"
    assert view.chapters[0].title == "Intro"


@pytest.mark.req("IR-2")
@pytest.mark.parametrize(("seconds", "hms"), [(None, None), (0, "0:00"), (59, "0:59"), (605, "10:05")])
def test_video_view_duration_hms(seconds, hms):
    assert VideoView.from_video(video(duration_s=seconds)).duration_hms == hms


@pytest.mark.req("FR-8.4")
def test_description_chars_zero_gives_empty_description():
    assert VideoView.from_video(video(), description_chars=0).description == ""


@pytest.mark.req("FR-2.5", "FR-2.6")
def test_channel_view_hides_hidden_subscriber_count():
    hidden = Channel(
        id="UCLA00000000000000000001", title="LA", subscriber_count=1234, hidden_subscriber_count=True
    )
    shown = hidden.model_copy(update={"hidden_subscriber_count": False})
    assert ChannelView.from_channel(hidden).subscriber_count is None
    assert ChannelView.from_channel(shown).subscriber_count == 1234
    assert ChannelView.from_channel(shown).url == "https://www.youtube.com/channel/UCLA00000000000000000001"


@pytest.mark.req("IR-1")
def test_results_round_trip_through_json():
    result = schemas.SimilarVideosResult(
        seed=VideoView.from_video(video()),
        items=[schemas.RankedVideo(rank=1, video=VideoView.from_video(video()), score=0.9, reasons=["same"])],
        limited_metadata=True,
        candidates_considered=42,
    )
    again = schemas.SimilarVideosResult.model_validate_json(result.model_dump_json())
    assert again == result
