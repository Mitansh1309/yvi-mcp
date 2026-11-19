from datetime import UTC, datetime

import pytest

from yvi_mcp.errors import ErrorCode, YviError
from yvi_mcp.models import Category, Channel, Playlist, PlaylistItem, SearchHit, Subscription, Video
from yvi_mcp.providers.base import YouTubeProvider
from yvi_mcp.providers.fake import FakeYouTubeProvider

T = datetime(2025, 1, 1, tzinfo=UTC)


def v(i: int) -> Video:
    return Video(
        id=f"LA{i:09d}",
        title=f"Video {i}",
        channel_id="UCLA00000000000000000001",
        channel_title="LA 1",
        published_at=T,
        duration_s=60 * i,
        category_id="27",
    )


CH = Channel(id="UCLA00000000000000000001", title="LA 1", handle="@la_channel1")


def fake(**kw) -> FakeYouTubeProvider:
    base = dict(
        videos=[v(1), v(2), v(3)],
        channels=[CH],
        playlists=[Playlist(id="PL1", title="Mine", item_count=1, privacy_status="private")],
        subscriptions=[Subscription(channel_id=CH.id, title="LA 1", subscribed_at=T)],
        liked=[v(1), v(2)],
        categories=[Category(id="27", title="Education")],
        search_results={
            "linear algebra": [
                SearchHit(kind="video", id="LA000000002", title="Video 2", channel_id=CH.id, rank=1),
                SearchHit(kind="channel", id=CH.id, title="LA 1", channel_id=CH.id, rank=1),
            ]
        },
        playlist_items={
            "PL1": [PlaylistItem(playlist_id="PL1", video_id="LA000000001", position=0, added_at=T)]
        },
        usernames={"lauser": CH.id},
        me=CH,
    )
    base.update(kw)
    return FakeYouTubeProvider(**base)


@pytest.mark.req("CON-8", "IR-10")
def test_satisfies_protocol_and_reads():
    f = fake()
    assert isinstance(f, YouTubeProvider)
    assert [x.id for x in f.videos(["LA000000003", "missing0001", "LA000000001"])] == [
        "LA000000003",
        "LA000000001",
    ]
    assert [x.id for x in f.liked_videos(1)] == ["LA000000001"]
    assert f.channels([CH.id, "UCXX00000000000000000009"]) == [CH]
    assert f.channel_by_handle("LA_channel1") == CH
    assert f.channel_by_handle("@nobody") is None
    assert f.channel_by_username("lauser") == CH and f.channel_by_username("x") is None
    assert f.my_channel() == CH
    assert [p.id for p in f.my_playlists(10)] == ["PL1"]
    assert f.playlist_items("PL1", 10)[0].video_id == "LA000000001"
    assert f.playlist_items("PL404", 10) == []
    assert f.my_subscriptions(0) == []
    assert f.video_categories("IN")[0].title == "Education"


@pytest.mark.req("CON-8")
def test_search_by_query_and_kind():
    f = fake()
    assert [h.id for h in f.search("linear algebra", "video")] == ["LA000000002"]
    assert [h.id for h in f.search("linear algebra", "channel")] == [CH.id]
    assert f.search("unknown", "video") == []


@pytest.mark.req("CON-8")
def test_records_calls():
    f = fake()
    f.videos(["LA000000001"])
    f.search("linear algebra", "video", max_results=5, relevance_language="en")
    assert f.calls[0] == ("videos", {"ids": ["LA000000001"]})
    name, kwargs = f.calls[1]
    assert name == "search" and kwargs["max_results"] == 5 and kwargs["relevance_language"] == "en"
    assert f.call_count("search") == 1


@pytest.mark.req("TQ-4")
def test_failure_injection_raises_and_still_records():
    err = YviError(ErrorCode.QUOTA_EXCEEDED, "quota", hint="wait")
    f = fake(fail={"search": err})
    with pytest.raises(YviError) as info:
        f.search("linear algebra", "video")
    assert info.value is err
    assert f.call_count("search") == 1
    assert f.videos(["LA000000001"])  # other methods unaffected


@pytest.mark.req("FR-5.12")
def test_inserts_change_state():
    f = fake()
    pl = f.insert_playlist("New", "desc", "private")
    assert pl.id == "PLFAKE000001" and pl.privacy_status == "private"
    f.insert_playlist_item(pl.id, "LA000000002", 0)
    f.insert_playlist_item(pl.id, "LA000000003", 1)
    first = f.insert_playlist_item(pl.id, "LA000000001", 0)
    assert first.position == 0
    assert [i.video_id for i in f.playlist_items(pl.id, 50)] == ["LA000000001", "LA000000002", "LA000000003"]
    assert [i.position for i in f.playlist_items(pl.id, 50)] == [0, 1, 2]
    assert f.my_playlists(50)[-1].item_count == 3
    assert f.insert_playlist("Second", "", "unlisted").id == "PLFAKE000002"


@pytest.mark.req("FR-5.12")
def test_insert_errors():
    f = fake()
    with pytest.raises(YviError) as missing_playlist:
        f.insert_playlist_item("PL404", "LA000000001", 0)
    assert missing_playlist.value.code is ErrorCode.NOT_FOUND
    pl = f.insert_playlist("New", "", "private")
    with pytest.raises(YviError) as missing_video:
        f.insert_playlist_item(pl.id, "DELETED0001", 0)
    assert missing_video.value.code is ErrorCode.NOT_FOUND


@pytest.mark.req("NFR-SAFE-5")
def test_read_only_fake_refuses_writes():
    f = fake(read_only=True)
    with pytest.raises(YviError) as info:
        f.insert_playlist("t", "d", "private")
    assert info.value.code is ErrorCode.INSUFFICIENT_SCOPE
    assert f.my_playlists(50)[0].id == "PL1" and len(f.my_playlists(50)) == 1


@pytest.mark.req("CON-8")
def test_empty_fake():
    f = FakeYouTubeProvider()
    assert f.videos(["LA000000001"]) == [] and f.my_channel() is None and f.calls
