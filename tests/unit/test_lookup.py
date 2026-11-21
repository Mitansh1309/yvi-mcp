"""Lookup service over FakeYouTubeProvider (FR-8.1–FR-8.5, CON-7)."""

from datetime import UTC, date, datetime

import pytest

from yvi_mcp.errors import ErrorCode, YviError
from yvi_mcp.models import Category, Channel, Chapter, PlaylistItem, SearchHit, Video
from yvi_mcp.providers.base import FixedClock
from yvi_mcp.providers.fake import FakeYouTubeProvider
from yvi_mcp.server.context import AppContext
from yvi_mcp.services import lookup

CHANNEL_ID = "UCabcdefghijklmnopqrstuv"
OTHER_CHANNEL_ID = "UCzyxwvutsrqponmlkjihgfe"
CHAPTERS = "Intro text.\n0:00 Intro\n1:00 Vectors\n2:30 Matrices"


def video(video_id, *, duration_s=600, language="en", description="", **extra):
    return Video(
        id=video_id,
        title=f"Video {video_id}",
        channel_id=CHANNEL_ID,
        channel_title="Lab",
        published_at=datetime(2026, 1, 1, tzinfo=UTC),
        duration_s=duration_s,
        category_id="27",
        description=description,
        default_audio_language=language,
        **extra,
    )


CHANNEL = Channel(
    id=CHANNEL_ID, title="Lab", handle="@lab.one", uploads_playlist_id="UUabcdefghijklmnopqrstuv"
)
OTHER = Channel(id=OTHER_CHANNEL_ID, title="Other")


def make_ctx(settings_fixture, provider):
    return AppContext(
        settings=settings_fixture,
        clock=FixedClock(datetime(2026, 11, 20, 6, tzinfo=UTC)),
        provider=provider,
        ledger=None,
        guard=None,
        estimator=None,
    )


@pytest.fixture
def fake():
    videos = [
        video("AAAAAAAAAA1", description=CHAPTERS),
        video("AAAAAAAAAA2", duration_s=3000),
        video("AAAAAAAAAA3", language="hi"),
        video("PRIVATE0001", privacy_status="unlisted"),
        video("LIVENOW0001", duration_s=0, live_broadcast_content="live"),
        video("NODURATION1", duration_s=None),
    ]
    hits = [
        SearchHit(kind="video", id=v.id, title=v.title, channel_id=CHANNEL_ID, rank=n)
        for n, v in enumerate(videos[:3] + videos[5:], start=1)
    ]
    return FakeYouTubeProvider(
        videos=videos,
        channels=[CHANNEL, OTHER],
        categories=[Category(id="27", title="Education")],
        search_results={
            "linear algebra": hits,
            "Custom-Name": [
                SearchHit(kind="channel", id=OTHER_CHANNEL_ID, title="Other", channel_id="", rank=1)
            ],
        },
        usernames={"LabUser": CHANNEL_ID},
        playlist_items={
            "UUabcdefghijklmnopqrstuv": [
                PlaylistItem(playlist_id="UUabcdefghijklmnopqrstuv", video_id=v, position=n, added_at=None)
                for n, v in enumerate(["AAAAAAAAAA2", "AAAAAAAAAA1", "GONEGONE001"])
            ]
        },
    )


@pytest.fixture
def ctx(settings_fixture, fake):
    return make_ctx(settings_fixture, fake)


# --- resolve ------------------------------------------------------------------------------------------------


@pytest.mark.req("FR-8.1", "FR-8.3")
def test_resolve_video_id_and_url_make_no_api_call(ctx, fake):
    assert lookup.resolve(ctx, "AAAAAAAAAA1").model_dump(include={"kind", "id", "via"}) == {
        "kind": "video",
        "id": "AAAAAAAAAA1",
        "via": "id",
    }
    result = lookup.resolve(ctx, "https://youtu.be/AAAAAAAAAA1?si=x")
    assert (result.via, result.url) == ("url", "https://www.youtube.com/watch?v=AAAAAAAAAA1")
    assert fake.calls == []


@pytest.mark.req("FR-8.2")
def test_resolve_channel_id_makes_no_api_call(ctx, fake):
    result = lookup.resolve(ctx, f"https://youtube.com/channel/{CHANNEL_ID}")
    assert (result.kind, result.id, result.via) == ("channel", CHANNEL_ID, "url")
    assert fake.calls == []


@pytest.mark.req("FR-8.2")
def test_resolve_handle(ctx, fake):
    result = lookup.resolve(ctx, "@lab.one")
    assert (result.id, result.via) == (CHANNEL_ID, "handle")
    assert fake.call_count("channel_by_handle") == 1


@pytest.mark.req("FR-8.2")
def test_resolve_username(ctx, fake):
    result = lookup.resolve(ctx, "https://www.youtube.com/user/LabUser")
    assert (result.id, result.via) == (CHANNEL_ID, "username")
    assert fake.call_count("channel_by_username") == 1


@pytest.mark.req("FR-8.2")
def test_resolve_custom_url_makes_one_search_call(ctx, fake):
    result = lookup.resolve(ctx, "https://www.youtube.com/c/Custom-Name")
    assert (result.id, result.via) == (OTHER_CHANNEL_ID, "custom_search")
    assert fake.call_count("search") == 1
    assert fake.calls[0][1]["kind"] == "channel"
    assert fake.calls[0][1]["max_results"] == 1


@pytest.mark.req("FR-8.2")
@pytest.mark.parametrize(
    "ref", ["@nobody.here", "https://youtube.com/user/Nobody", "https://youtube.com/c/Nobody"]
)
def test_unknown_channel_is_not_found_with_hint(ctx, ref):
    with pytest.raises(YviError) as raised:
        lookup.resolve(ctx, ref)
    assert raised.value.code is ErrorCode.NOT_FOUND
    assert raised.value.hint == "Check the handle or paste the channel URL"


@pytest.mark.req("FR-8.3")
def test_resolve_invalid_ref_raises_before_any_call(ctx, fake):
    with pytest.raises(YviError) as raised:
        lookup.resolve(ctx, "ftp://x")
    assert raised.value.code is ErrorCode.INVALID_INPUT
    assert fake.calls == []


# --- video details ------------------------------------------------------------------------------------------


@pytest.mark.req("FR-8.4", "FR-8.5")
def test_one_bad_id_among_three_gives_two_videos_and_one_error(ctx, fake):
    result = lookup.get_video_details(ctx, ["AAAAAAAAAA1", "MISSING0001", "AAAAAAAAAA2"])
    assert [v.id for v in result.videos] == ["AAAAAAAAAA1", "AAAAAAAAAA2"]
    assert [(e.ref, e.code, e.message) for e in result.errors] == [
        ("MISSING0001", "NOT_FOUND", "Video not found, private or deleted")
    ]
    assert fake.call_count("videos") == 1


@pytest.mark.req("FR-8.3")
def test_invalid_ref_causes_no_provider_call(ctx, fake):
    result = lookup.get_video_details(ctx, ["not a video", "ftp://x"])
    assert result.videos == []
    assert [e.code for e in result.errors] == ["INVALID_INPUT", "INVALID_INPUT"]
    assert fake.calls == []


@pytest.mark.req("FR-8.4")
def test_description_truncation(ctx):
    result = lookup.get_video_details(ctx, ["AAAAAAAAAA1"], description_chars=5)
    assert result.videos[0].description == "Intro"


@pytest.mark.req("FR-8.4", "CON-7")
def test_view_fields_and_chapters_filled(ctx):
    view = lookup.get_video_details(ctx, ["https://youtu.be/AAAAAAAAAA1"]).videos[0]
    assert view.chapters == [
        Chapter(start_s=0, title="Intro"),
        Chapter(start_s=60, title="Vectors"),
        Chapter(start_s=150, title="Matrices"),
    ]
    assert (view.url, view.duration_hms, view.category_name) == (
        "https://www.youtube.com/watch?v=AAAAAAAAAA1",
        "10:00",
        "Education",
    )


@pytest.mark.req("FR-8.5")
def test_non_public_and_live_are_returned_with_warnings(ctx):
    result = lookup.get_video_details(ctx, ["PRIVATE0001", "LIVENOW0001", "AAAAAAAAAA1"])
    assert [v.id for v in result.videos] == ["PRIVATE0001", "LIVENOW0001", "AAAAAAAAAA1"]
    assert len(result.warnings) == 2
    assert "unlisted" in result.warnings[0]
    assert "live" in result.warnings[1]


@pytest.mark.req("FR-8.4")
def test_duplicate_refs_are_fetched_and_returned_once(ctx, fake):
    result = lookup.get_video_details(ctx, ["AAAAAAAAAA1", "https://youtu.be/AAAAAAAAAA1"])
    assert [v.id for v in result.videos] == ["AAAAAAAAAA1"]
    assert fake.calls[0][1]["ids"] == ["AAAAAAAAAA1"]


# --- channel details ----------------------------------------------------------------------------------------


@pytest.mark.req("FR-8.2", "FR-8.4")
def test_channel_details_with_recent_uploads(ctx, fake):
    result = lookup.get_channel_details(ctx, "@lab.one", recent_uploads=3)
    assert result.channel.id == CHANNEL_ID
    assert [v.id for v in result.recent_uploads] == ["AAAAAAAAAA2", "AAAAAAAAAA1"]
    assert fake.call_count("playlist_items") == 1
    assert fake.call_count("videos") == 1


@pytest.mark.req("FR-8.2")
def test_channel_details_by_id_and_zero_uploads(ctx, fake):
    result = lookup.get_channel_details(ctx, CHANNEL_ID, recent_uploads=0)
    assert result.channel.id == CHANNEL_ID
    assert result.recent_uploads == []
    assert fake.call_count("playlist_items") == 0


@pytest.mark.req("FR-8.2")
def test_channel_without_uploads_playlist(ctx, fake):
    result = lookup.get_channel_details(ctx, OTHER_CHANNEL_ID)
    assert result.recent_uploads == []
    assert fake.call_count("playlist_items") == 0


@pytest.mark.req("FR-8.2")
def test_channel_details_unknown_id_is_not_found(ctx):
    with pytest.raises(YviError) as raised:
        lookup.get_channel_details(ctx, "UC0000000000000000000000")
    assert raised.value.code is ErrorCode.NOT_FOUND


# --- search -------------------------------------------------------------------------------------------------


@pytest.mark.req("FR-8.1")
def test_search_without_filters_keeps_search_order(ctx, fake):
    result = lookup.search_videos(ctx, "linear algebra", max_results=3)
    assert [i.video.id for i in result.items] == ["AAAAAAAAAA1", "AAAAAAAAAA2", "AAAAAAAAAA3"]
    assert [i.rank for i in result.items] == [1, 2, 3]
    assert result.items[0].score is None
    assert result.items[1].reasons == ["search rank 2"]
    assert fake.calls[0][1]["max_results"] == 3


@pytest.mark.req("FR-8.1", "FR-5.4")
def test_search_filters_remove_long_and_wrong_language_videos(ctx, fake):
    result = lookup.search_videos(ctx, "linear algebra", max_duration_minutes=20, language="English")
    assert [i.video.id for i in result.items] == ["AAAAAAAAAA1"]
    assert result.items[0].reasons == ["search rank 1"]
    assert fake.calls[0][1]["max_results"] == 50
    assert fake.calls[0][1]["relevance_language"] == "en"
    assert "3 search results" in result.warnings[0]


@pytest.mark.req("FR-8.1")
def test_search_min_duration_filter(ctx):
    result = lookup.search_videos(ctx, "linear algebra", min_duration_minutes=20)
    assert [i.video.id for i in result.items] == ["AAAAAAAAAA2"]


@pytest.mark.req("FR-8.1")
def test_search_trims_to_max_results_after_filtering(ctx):
    result = lookup.search_videos(ctx, "linear algebra", max_results=1, language="en")
    assert [i.video.id for i in result.items] == ["AAAAAAAAAA1"]


@pytest.mark.req("FR-8.1")
@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("2025-01-31", datetime(2025, 1, 31, tzinfo=UTC)),
        (date(2025, 1, 31), datetime(2025, 1, 31, tzinfo=UTC)),
        (datetime(2025, 1, 31, 8, tzinfo=UTC), datetime(2025, 1, 31, 8, tzinfo=UTC)),
    ],
)
def test_search_published_after_is_passed_as_datetime(ctx, fake, value, expected):
    lookup.search_videos(ctx, "linear algebra", published_after=value)
    assert fake.calls[0][1]["published_after"] == expected


@pytest.mark.req("FR-8.1")
def test_search_with_no_hits_makes_no_videos_call(ctx, fake):
    assert lookup.search_videos(ctx, "nothing matches").items == []
    assert fake.call_count("videos") == 0


@pytest.mark.req("FR-8.3")
@pytest.mark.parametrize(
    ("kwargs", "field"),
    [
        ({"query": "  "}, "query"),
        ({"query": "x", "max_results": 0}, "max_results"),
        ({"query": "x", "language": "Klingon"}, "language"),
        ({"query": "x", "published_after": "last week"}, "published_after"),
        ({"query": "x", "max_duration_minutes": 5, "min_duration_minutes": 10}, "min_duration_minutes"),
    ],
)
def test_search_invalid_input_names_the_field(ctx, fake, kwargs, field):
    with pytest.raises(YviError) as raised:
        lookup.search_videos(ctx, **kwargs)
    assert raised.value.code is ErrorCode.INVALID_INPUT
    assert field in str(raised.value)
    assert raised.value.hint
    assert fake.call_count("search") == 0
