import copy
import json
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest

from yvi_mcp.config import Settings
from yvi_mcp.errors import ErrorCode, YviError
from yvi_mcp.providers.api_provider import PARTS, ApiYouTubeProvider
from yvi_mcp.providers.base import ApiCall, YouTubeProvider

DATA = Path(__file__).resolve().parents[1] / "data" / "api"


def load(name: str) -> dict:
    return json.loads((DATA / name).read_text(encoding="utf-8"))


VIDEOS = load("videos_list.json")
CHANNELS = load("channels_list.json")
SEARCH = load("search_list.json")
USER = load("user_data.json")


def video_item(video_id: str) -> dict:
    item = copy.deepcopy(VIDEOS["items"][0])
    item["id"] = video_id
    return item


class StubTransport:
    """Records every ApiCall and answers with a function of the call."""

    def __init__(self, respond):
        self.respond = respond
        self.calls: list[ApiCall] = []

    def send(self, call: ApiCall) -> dict:
        self.calls.append(call)
        return self.respond(call)


def settings(**kw) -> Settings:
    return Settings(_env_file=None, mode="live", **kw)


def provider(respond, **kw) -> tuple[ApiYouTubeProvider, StubTransport]:
    transport = StubTransport(respond)
    return ApiYouTubeProvider(transport, settings(**kw)), transport


# --------------------------------------------------------------------------- videos


@pytest.mark.req("IR-11", "IR-10")
def test_120_ids_are_batched_into_3_calls_in_input_order():
    ids = [f"LA{i:09d}" for i in range(1, 121)]

    def respond(call):
        requested = call.params["id"].split(",")
        # answer in reverse order and drop one id, like the real API may
        return {"items": [video_item(i) for i in reversed(requested) if i != "LA000000007"]}

    p, t = provider(respond)
    result = p.videos(ids)
    assert len(t.calls) == 3
    assert [len(c.params["id"].split(",")) for c in t.calls] == [50, 50, 20]
    assert [v.id for v in result] == [i for i in ids if i != "LA000000007"]  # input order, missing skipped
    assert all(c.api_method == "videos.list" and c.http_method == "GET" for c in t.calls)
    assert all(c.params["part"] == PARTS["videos.list"] for c in t.calls)
    assert all(not c.user_scoped for c in t.calls)
    assert all("maxResults" not in c.params for c in t.calls)


@pytest.mark.req("IR-11")
def test_duplicate_and_empty_ids_requested_once():
    p, t = provider(lambda call: {"items": [video_item("LA000000001")]})
    assert [v.id for v in p.videos(["LA000000001", "", "LA000000001"])] == ["LA000000001"]
    assert t.calls[0].params["id"] == "LA000000001"
    assert p.videos([]) == [] and len(t.calls) == 1


@pytest.mark.req("IR-10", "FR-5.3", "FR-5.4")
def test_video_field_mapping():
    p, _ = provider(lambda call: VIDEOS)
    v, live = p.videos(["LA000000001", "LIVENOW0001"])
    assert v.title == "Eigenvalues and eigenvectors, visually"
    assert v.channel_id == "UCLA00000000000000000001" and v.channel_title == "LA Channel 1"
    assert v.published_at == datetime(2024, 5, 1, 12, 0, tzinfo=UTC)
    assert v.duration_s == 12 * 60 + 3
    assert v.category_id == "27"
    assert v.tags == ["linear algebra", "eigenvalues", "matrix"]
    assert v.description.startswith("0:00 Intro")
    assert v.language == "en"
    assert v.topic_categories == ["https://en.wikipedia.org/wiki/Mathematics"]
    assert (v.view_count, v.like_count, v.comment_count) == (12345, 678, 9)
    assert v.privacy_status == "public" and v.embeddable is True
    assert v.live_broadcast_content == "none"
    assert live.live_broadcast_content == "live" and live.duration_s == 0
    assert live.tags == [] and live.description == "" and live.like_count is None
    assert live.embeddable is False and live.category_id is None


@pytest.mark.req("FR-3.1", "IR-11")
def test_liked_videos_paginates_and_stops_at_max_items():
    def respond(call):
        page = call.params.get("pageToken")
        start = {None: 0, "P2": 50, "P3": 100}[page]
        items = [video_item(f"LA{start + i:09d}") for i in range(1, 51)]
        nxt = {None: "P2", "P2": "P3", "P3": None}[page]
        return {"items": items, **({"nextPageToken": nxt} if nxt else {})}

    p, t = provider(respond)
    result = p.liked_videos(max_items=70)
    assert len(result) == 70
    assert len(t.calls) == 2
    assert [c.params["maxResults"] for c in t.calls] == ["50", "20"]
    assert t.calls[1].params["pageToken"] == "P2"
    assert all(c.params["myRating"] == "like" and c.user_scoped for c in t.calls)
    assert "pageToken" not in t.calls[0].params


@pytest.mark.req("FR-3.1")
def test_pagination_stops_when_no_next_page_and_zero_max():
    p, t = provider(lambda call: {"items": [video_item("LA000000001")]})
    assert len(p.liked_videos(max_items=200)) == 1
    assert len(t.calls) == 1
    assert p.liked_videos(max_items=0) == [] and len(t.calls) == 1


# --------------------------------------------------------------------------- channels


@pytest.mark.req("IR-10", "FR-2.2", "FR-2.5")
def test_channel_field_mapping():
    p, t = provider(lambda call: CHANNELS)
    la, hidden = p.channels(["UCLA00000000000000000001", "UCXX00000000000000000002"])
    assert t.calls[0].params["part"] == PARTS["channels.list"]
    assert la.title == "LA Channel 1"
    assert la.handle == "@la_channel1" and la.custom_url == "@la_channel1"
    assert la.keywords == ["linear algebra", "matrices", "maths"]
    assert la.uploads_playlist_id == "UULA00000000000000000001"
    assert (la.subscriber_count, la.video_count, la.country, la.default_language) == (4200, 30, "IN", "en")
    assert la.hidden_subscriber_count is False
    assert hidden.hidden_subscriber_count is True and hidden.subscriber_count is None
    assert hidden.handle is None
    assert hidden.keywords == ["unbalanced", "quote", "maths"]  # malformed quotes fall back to split


@pytest.mark.req("FR-8.2")
@pytest.mark.parametrize("handle", ["la_channel1", "@la_channel1", "  @la_channel1 "])
def test_channel_by_handle_sends_for_handle(handle):
    p, t = provider(lambda call: {"items": [CHANNELS["items"][0]]})
    assert p.channel_by_handle(handle).id == "UCLA00000000000000000001"
    assert t.calls[0].params["forHandle"] == "@la_channel1"
    assert not t.calls[0].user_scoped


@pytest.mark.req("FR-8.2")
def test_channel_by_username_and_not_found():
    p, t = provider(lambda call: {"pageInfo": {"totalResults": 0}})
    assert p.channel_by_username("someuser") is None
    assert t.calls[0].params["forUsername"] == "someuser"


@pytest.mark.req("FR-6.1")
def test_my_channel_is_user_scoped():
    p, t = provider(lambda call: {"items": [CHANNELS["items"][0]]})
    assert p.my_channel().id == "UCLA00000000000000000001"
    assert t.calls[0].params["mine"] == "true" and t.calls[0].user_scoped


# --------------------------------------------------------------------------- playlists, subs, categories


@pytest.mark.req("IR-10", "IR-11")
def test_user_data_methods():
    p, t = provider(lambda call: USER[call.api_method])

    (playlist,) = p.my_playlists(20)
    assert (playlist.id, playlist.title, playlist.item_count, playlist.privacy_status) == (
        "PLTEST000001",
        "Maths for later",
        12,
        "private",
    )
    (sub,) = p.my_subscriptions(200)
    assert sub.channel_id == "UCLA00000000000000000001"
    assert sub.subscribed_at == datetime(2025, 8, 14, 9, 30, tzinfo=UTC)
    (item,) = p.playlist_items("PLTEST000001", 50)
    assert (item.playlist_id, item.video_id, item.position) == ("PLTEST000001", "LA000000001", 0)
    assert item.added_at == datetime(2025, 10, 1, 18, 0, tzinfo=UTC)
    cats = p.video_categories("IN")
    assert [(c.id, c.title) for c in cats] == [("27", "Education"), ("28", "Science & Technology")]

    by_method = {c.api_method: c for c in t.calls}
    assert by_method["playlists.list"].user_scoped and by_method["playlists.list"].params["mine"] == "true"
    sub_call = by_method["subscriptions.list"]
    assert (
        sub_call.user_scoped and sub_call.params["order"] == "relevance" and sub_call.params["mine"] == "true"
    )
    assert by_method["playlistItems.list"].params["playlistId"] == "PLTEST000001"
    assert by_method["videoCategories.list"].params["regionCode"] == "IN"
    for call in t.calls:
        assert call.params["part"] == PARTS[call.api_method]


# --------------------------------------------------------------------------- search


@pytest.mark.req("NFR-SAFE-4", "FR-1.2")
def test_search_is_one_call_with_safe_search_and_type():
    p, t = provider(lambda call: SEARCH)
    hits = p.search("linear algebra", "video", max_results=10)
    assert len(t.calls) == 1
    params = t.calls[0].params
    assert params["q"] == "linear algebra" and params["type"] == "video"
    assert params["safeSearch"] == "moderate"
    assert params["maxResults"] == "10" and params["order"] == "relevance"
    assert params["part"] == "snippet"
    for absent in ("videoDuration", "publishedAfter", "relevanceLanguage", "channelId"):
        assert absent not in params
    assert [(h.id, h.rank, h.kind) for h in hits] == [
        ("LA000000002", 1, "video"),
        ("LA000000003", 2, "video"),
    ]
    assert hits[0].channel_id == "UCLA00000000000000000001"


@pytest.mark.req("NFR-SAFE-4")
def test_search_safe_search_follows_settings():
    p, t = provider(lambda call: {"items": []}, safe_search="strict")
    p.search("x", "video")
    assert t.calls[0].params["safeSearch"] == "strict"


@pytest.mark.req("FR-5.5", "FR-1.1")
def test_search_optional_filters():
    p, t = provider(lambda call: {"items": []})
    ist = timezone(timedelta(hours=5, minutes=30))
    p.search(
        "q",
        "video",
        max_results=500,
        published_after=datetime(2025, 1, 1, 5, 30, tzinfo=ist),
        relevance_language="hi",
        video_duration="medium",
        channel_id="UCLA00000000000000000001",
        order="date",
    )
    params = t.calls[0].params
    assert params["maxResults"] == "50"  # capped at the API maximum
    assert params["publishedAfter"] == "2025-01-01T00:00:00Z"
    assert params["relevanceLanguage"] == "hi"
    assert params["videoDuration"] == "medium"
    assert params["channelId"] == "UCLA00000000000000000001"
    assert params["order"] == "date"


@pytest.mark.req("FR-2.3")
def test_channel_search_maps_channel_ids_and_ignores_duration():
    response = {
        "items": [
            {
                "id": {"kind": "youtube#channel", "channelId": "UCLA00000000000000000002"},
                "snippet": {"title": "LA 2"},
            }
        ]
    }
    p, t = provider(lambda call: response)
    (hit,) = p.search("maths", "channel", video_duration="short", published_after=datetime(2025, 1, 1))
    assert (hit.kind, hit.id, hit.channel_id) == (
        "channel",
        "UCLA00000000000000000002",
        "UCLA00000000000000000002",
    )
    assert "videoDuration" not in t.calls[0].params
    assert t.calls[0].params["publishedAfter"] == "2025-01-01T00:00:00Z"  # naive treated as UTC


# --------------------------------------------------------------------------- writes


@pytest.mark.req("FR-5.11", "IR-11")
def test_inserts_build_post_calls():
    p, t = provider(lambda call: USER[call.api_method], read_only=False)
    playlist = p.insert_playlist("Linear algebra - 1h00m (YVI)", "Created by YVI-MCP", "private")
    item = p.insert_playlist_item("PLTEST000099", "LA000000001", 0)
    assert playlist.id == "PLTEST000099" and playlist.privacy_status == "private"
    assert (item.playlist_id, item.video_id, item.position) == ("PLTEST000099", "LA000000001", 0)
    create, add = t.calls
    assert (create.api_method, create.http_method, create.path) == ("playlists.insert", "POST", "/playlists")
    assert create.body == {
        "snippet": {"title": "Linear algebra - 1h00m (YVI)", "description": "Created by YVI-MCP"},
        "status": {"privacyStatus": "private"},
    }
    assert create.params == {"part": "snippet,status"} and create.user_scoped
    assert (add.api_method, add.http_method, add.path) == ("playlistItems.insert", "POST", "/playlistItems")
    assert add.body["snippet"] == {
        "playlistId": "PLTEST000099",
        "position": 0,
        "resourceId": {"kind": "youtube#video", "videoId": "LA000000001"},
    }
    assert add.params == {"part": "snippet"} and add.user_scoped


@pytest.mark.req("NFR-SAFE-5")
@pytest.mark.parametrize("method", ["insert_playlist", "insert_playlist_item"])
def test_read_only_inserts_raise_before_any_call(method):
    p, t = provider(lambda call: pytest.fail("no call expected"), read_only=True)
    args = ("t", "d", "private") if method == "insert_playlist" else ("PL1", "LA000000001", 0)
    with pytest.raises(YviError) as info:
        getattr(p, method)(*args)
    assert info.value.code is ErrorCode.INSUFFICIENT_SCOPE
    assert "YVI_READ_ONLY=true" in info.value.hint
    assert t.calls == []


@pytest.mark.req("NFR-SAFE-5")
def test_fixture_mode_defaults_to_read_only():
    p = ApiYouTubeProvider(StubTransport(lambda call: {}), Settings(_env_file=None, mode="fixture"))
    with pytest.raises(YviError):
        p.insert_playlist("t", "d", "private")


# --------------------------------------------------------------------------- protocol and errors


@pytest.mark.req("IR-10", "CON-8")
def test_satisfies_protocol():
    p, _ = provider(lambda call: {})
    assert isinstance(p, YouTubeProvider)


@pytest.mark.req("IR-12")
def test_transport_errors_propagate_unchanged():
    err = YviError(ErrorCode.QUOTA_EXCEEDED, "quota", hint="wait")

    def respond(call):
        raise err

    p, _ = provider(respond)
    with pytest.raises(YviError) as info:
        p.videos(["LA000000001"])
    assert info.value is err


@pytest.mark.req("IR-11")
def test_no_key_or_token_in_params():
    p, t = provider(lambda call: {"items": []}, api_key="TEST-api-key")
    p.videos(["LA000000001"])
    p.search("q", "video")
    p.my_playlists(5)
    for call in t.calls:
        assert "key" not in call.params and "access_token" not in call.params
        assert "TEST-api-key" not in json.dumps(call.params)
