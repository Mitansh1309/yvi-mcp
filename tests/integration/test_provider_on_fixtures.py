"""Map real provider calls to domain models using the fixture transport (IR-10, CON-8)."""

from datetime import UTC, datetime

import pytest

from yvi_mcp.errors import ErrorCode, YviError
from yvi_mcp.models import Category, Channel, Playlist, PlaylistItem, SearchHit, Subscription, Video
from yvi_mcp.providers.api_provider import ApiYouTubeProvider
from yvi_mcp.transports.fixture import FixtureTransport

VIDEO = "LA000000001"
CHANNEL = f"UCLA{1:020d}"


@pytest.fixture
def provider(settings_fixture):
    return ApiYouTubeProvider(FixtureTransport(fail={}), settings_fixture)


@pytest.mark.req("IR-10", "CON-8")
def test_video_batches_and_special_resources_map_to_video_models(provider):
    ids = [f"{code}{i:09d}" for code in ("LA", "PY") for i in range(1, 31)]
    videos = provider.videos(
        ids + ["PRIVATE0001", "DELETED0001", "LIVENOW0001", "LONGVID0001", "NOTAGS00001"]
    )
    assert all(isinstance(video, Video) for video in videos)
    assert [video.id for video in videos] == ids + ["LIVENOW0001", "LONGVID0001", "NOTAGS00001"]
    live, long_video, notags = videos[-3:]
    assert live.live_broadcast_content == "live" and live.duration_s == 0
    assert long_video.duration_s == 90_000
    assert notags.tags == [] and notags.description == ""


@pytest.mark.req("IR-10", "CON-8")
def test_lookup_and_profile_methods_return_provider_models(provider):
    (channel,) = provider.channels([CHANNEL, f"UCXX{99:020d}"])
    assert isinstance(channel, Channel) and channel.id == CHANNEL
    assert provider.channel_by_handle("la_channel1") == provider.channel_by_username("la_channel1") == channel
    assert provider.channel_by_handle("@missing") is None
    own = provider.my_channel()
    assert isinstance(own, Channel) and own.id == "UCMEDEFAULT0000000000000"

    liked = provider.liked_videos(50)
    assert len(liked) == 40 and all(isinstance(item, Video) for item in liked)
    subscriptions = provider.my_subscriptions(50)
    assert len(subscriptions) == 8 and all(isinstance(item, Subscription) for item in subscriptions)
    assert subscriptions[0].subscribed_at > subscriptions[-1].subscribed_at
    playlists = provider.my_playlists(50)
    assert len(playlists) == 3 and all(isinstance(playlist, Playlist) for playlist in playlists)
    items = provider.playlist_items(playlists[0].id, 50)
    assert 10 <= len(items) <= 15 and all(isinstance(item, PlaylistItem) and item.added_at for item in items)
    uploads = provider.playlist_items(channel.uploads_playlist_id, 50)
    assert len(uploads) == channel.video_count
    categories = provider.video_categories("IN")
    assert all(isinstance(category, Category) for category in categories)
    assert next(category.title for category in categories if category.id == "27") == "Education"


@pytest.mark.req("IR-10", "CON-8")
def test_search_results_map_to_ranked_video_and_channel_models(provider):
    published_after = datetime(2022, 1, 1, tzinfo=UTC)
    hits = provider.search(
        "linear algebra",
        "video",
        10,
        channel_id=CHANNEL,
        video_duration="medium",
        published_after=published_after,
    )
    assert hits and all(isinstance(hit, SearchHit) and hit.kind == "video" for hit in hits)
    assert [hit.rank for hit in hits] == list(range(1, len(hits) + 1))
    assert all(
        video.channel_id == CHANNEL
        and video.published_at >= published_after
        and 240 <= video.duration_s <= 1200
        for video in provider.videos([hit.id for hit in hits])
    )
    channels = provider.search("linear algebra", "channel", 3)
    assert channels[0].id == channels[0].channel_id == CHANNEL
    assert all(isinstance(hit, SearchHit) and hit.kind == "channel" for hit in channels)


@pytest.mark.req("IR-10", "CON-8")
def test_inserted_playlist_reads_back_all_pages_without_duplicates(provider):
    playlist = provider.insert_playlist("Local test playlist", "Document the fixtures", "private")
    assert isinstance(playlist, Playlist) and playlist.id == "PLFIX000001"
    ids = [f"{code}{i:09d}" for code, size in (("LA", 30), ("PY", 30), ("ML", 5)) for i in range(1, size + 1)]
    for index, video_id in enumerate(ids):
        item = provider.insert_playlist_item(playlist.id, video_id, index)
        assert isinstance(item, PlaylistItem) and item.position == index and item.added_at is not None
    assert provider.my_playlists(50)[0].item_count == 65
    assert [item.video_id for item in provider.playlist_items(playlist.id, 65)] == ids


@pytest.mark.req("CON-8", "TQ-5")
def test_signed_in_profiles_and_injected_errors_map_through_provider(settings_fixture):
    empty = ApiYouTubeProvider(FixtureTransport(profile="empty", fail={}), settings_fixture)
    assert empty.my_channel() is not None and empty.liked_videos(50) == empty.my_playlists(50) == []
    nochannel = ApiYouTubeProvider(FixtureTransport(profile="nochannel", fail={}), settings_fixture)
    assert nochannel.my_channel() is None
    with pytest.raises(YviError) as missing:
        nochannel.insert_playlist("Unable to create", "", "private")
    assert missing.value.code == ErrorCode.CHANNEL_REQUIRED

    faulting = ApiYouTubeProvider(FixtureTransport(fail={"videos.list": "backendError:1"}), settings_fixture)
    with pytest.raises(YviError) as error:
        faulting.videos([VIDEO])
    assert (error.value.code, error.value.api_reason) == (ErrorCode.UPSTREAM_ERROR, "backendError")
    assert faulting.videos([VIDEO])[0].id == VIDEO
