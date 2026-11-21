"""Exercise the fixture's YouTube request and response boundaries (IR-10, TQ-5)."""

import json
from importlib.resources import files

import pytest

from yvi_mcp.errors import ErrorCode, YviError
from yvi_mcp.providers.base import ApiCall
from yvi_mcp.transports.fixture import FixtureTransport

VIDEO = "LA000000001"
OTHER_VIDEO = "LA000000002"
CHANNEL = f"UCLA{1:020d}"


@pytest.fixture
def transport():
    return FixtureTransport(fail={})


def _request(method, **params):
    return ApiCall(f"{method}.list", "GET", f"/{method}", params)


def _create(title="Offline playlist", status=None):
    body = {"snippet": {"title": title, "description": "Synthetic scenario"}}
    if status is not None:
        body["status"] = {"privacyStatus": status}
    return ApiCall("playlists.insert", "POST", "/playlists", body=body, user_scoped=True)


def _add(playlist, video, position):
    snippet = {
        "playlistId": playlist,
        "resourceId": {"kind": "youtube#video", "videoId": video},
    }
    if position is not None:
        snippet["position"] = position
    return ApiCall(
        "playlistItems.insert", "POST", "/playlistItems", body={"snippet": snippet}, user_scoped=True
    )


@pytest.mark.req("IR-10", "TQ-5")
@pytest.mark.parametrize(
    ("call", "response_kind", "item_kind"),
    [
        (_request("videos", id=VIDEO), "video", "video"),
        (_request("videos", myRating="like"), "video", "video"),
        (_request("channels", id=CHANNEL), "channel", "channel"),
        (_request("playlists", mine="true"), "playlist", "playlist"),
        (_request("playlistItems", playlistId="PLSYNTH000001"), "playlistItem", "playlistItem"),
        (_request("subscriptions", mine="true"), "subscription", "subscription"),
        (_request("videoCategories", regionCode="IN"), "videoCategory", "videoCategory"),
        (_request("search", q="linear algebra"), "search", "searchResult"),
    ],
)
def test_list_methods_return_youtube_response_shapes(transport, call, response_kind, item_kind):
    page = transport.send(call)
    assert page["kind"] == f"youtube#{response_kind}ListResponse"
    assert page["etag"] == transport.send(call)["etag"]
    assert page["items"] and all(item["kind"] == f"youtube#{item_kind}" for item in page["items"])
    assert page["pageInfo"]["totalResults"] >= page["pageInfo"]["resultsPerPage"] == len(page["items"])


@pytest.mark.req("IR-10")
def test_id_lookup_skips_missing_private_and_duplicate_videos(transport):
    ids = f"{OTHER_VIDEO},PRIVATE0001,DELETED0001,{VIDEO},{OTHER_VIDEO},LIVENOW0001"
    assert [item["id"] for item in transport.send(_request("videos", id=ids))["items"]] == [
        OTHER_VIDEO,
        VIDEO,
        "LIVENOW0001",
    ]
    assert transport.send(_request("videoCategories", id="28,missing"))["items"][0]["id"] == "28"
    assert transport.send(_request("subscriptions"))["items"] == []


@pytest.mark.req("IR-10")
@pytest.mark.parametrize(
    "params", [{"forHandle": "@LA_Channel1"}, {"forHandle": "la_channel1"}, {"forUsername": "LA_Channel1"}]
)
def test_channel_lookup_accepts_handles_and_legacy_slugs(transport, params):
    assert [item["id"] for item in transport.send(_request("channels", **params))["items"]] == [CHANNEL]
    assert transport.send(_request("channels", forHandle="@absent"))["items"] == []


def _video(video_id, *, duration="PT10M", title="", **snippet):
    return {
        "id": video_id,
        "kind": "youtube#video",
        "snippet": {
            "title": title,
            "channelId": CHANNEL,
            "publishedAt": "2025-01-01T00:00:00Z",
            **snippet,
        },
        "contentDetails": {"duration": duration},
    }


def _search_ids(transport, **params):
    kind = params.get("type", "video")
    page = transport.send(_request("search", **params))
    return [item["id"][f"{kind}Id"] for item in page["items"]]


@pytest.mark.req("IR-10", "TQ-5")
def test_search_scores_title_tags_and_description_and_boosts_matching_language():
    videos = [
        _video("XX000000003", tags=["matrix"], description="matrix", defaultLanguage="hi"),
        _video("XX000000002", title="Matrix", defaultLanguage="en"),
        _video("XX000000001", description="matrix matrix"),
        _video("XX000000004", title="Unrelated"),
        {**_video("PRIVATE0001", title="Matrix Matrix"), "status": {"privacyStatus": "private"}},
        {**_video("XX000000005", title="Matrix Matrix"), "status": {"privacyStatus": "unlisted"}},
    ]
    fixture = FixtureTransport(corpus={"videos": {item["id"]: item for item in videos}}, fail={})
    assert _search_ids(fixture, q="matrix") == ["XX000000002", "XX000000003", "XX000000001"]
    assert _search_ids(fixture, q="matrix", relevanceLanguage="hi-IN") == [
        "XX000000003",
        "XX000000002",
        "XX000000001",
    ]


@pytest.mark.req("IR-10")
def test_channel_search_uses_branding_keywords(transport):
    query = _request("search", type="channel", q="matrix", maxResults="10")
    hits = transport.send(query)["items"]
    assert [item["id"]["channelId"] for item in hits][:3] == [f"UCLA{index:020d}" for index in (1, 2, 3)]
    assert hits[0]["snippet"]["channelId"] == CHANNEL
    assert hits == transport.send(query)["items"]


@pytest.mark.req("IR-10", "TQ-5")
def test_search_filters_duration_boundaries_channel_and_publication_since():
    videos = [
        _video("XX000000001", duration="PT3M59S"),
        _video("XX000000002", duration="PT4M"),
        _video("XX000000003", duration="PT20M"),
        _video("XX000000004", duration="PT20M1S"),
        _video("XX000000005", duration="PT0S"),
        _video("XX000000006", duration="PT4M", publishedAt="2024-12-31T23:59:59Z"),
        _video("XX000000007", duration="PT4M", channelId=f"UCXX{1:020d}"),
    ]
    fixture = FixtureTransport(corpus={"videos": {item["id"]: item for item in videos}}, fail={})
    filters = {"publishedAfter": "2025-01-01T05:30:00+05:30", "channelId": CHANNEL}
    assert _search_ids(fixture, videoDuration="short", **filters) == ["XX000000001"]
    assert _search_ids(fixture, videoDuration="medium", **filters) == ["XX000000002", "XX000000003"]
    assert _search_ids(fixture, videoDuration="long", **filters) == ["XX000000004"]
    assert "XX000000005" in _search_ids(fixture, videoDuration="any", **filters)


@pytest.mark.req("IR-10", "TQ-5")
def test_paging_preserves_offsets_for_interleaved_queries_and_a_smaller_final_page(transport):
    first = transport.send(_request("search", q="linear algebra", maxResults="10"))
    assert first["nextPageToken"] == "P2"
    other = transport.send(_request("search", q="linear algebra", maxResults="7"))
    assert other["nextPageToken"] != first["nextPageToken"]

    second = transport.send(_request("search", q="linear algebra", maxResults="10", pageToken="P2"))
    assert second["nextPageToken"] == "P3"
    third = transport.send(_request("search", q="linear algebra", maxResults="2", pageToken="P3"))
    other_second = transport.send(
        _request("search", q="linear algebra", maxResults="3", pageToken=other["nextPageToken"])
    )
    all_items = transport.send(_request("search", q="linear algebra", maxResults="50"))["items"]
    assert first["items"] + second["items"] + third["items"] == all_items[:22]
    assert other["items"] + other_second["items"] == first["items"]
    final = transport.send(_request("search", q="linear algebra", maxResults="25", pageToken="P3"))
    assert final["items"] == all_items[20:] and "nextPageToken" not in final


@pytest.mark.req("IR-10", "TQ-5")
@pytest.mark.parametrize(
    ("params", "reason"),
    [
        ({"maxResults": "bogus"}, "invalidParameter"),
        ({"maxResults": "51"}, "invalidParameter"),
        ({"pageToken": "bad"}, "invalidPageToken"),
        ({"pageToken": "P1"}, "invalidPageToken"),
        ({"publishedAfter": "bogus"}, "invalidParameter"),
        ({"publishedAfter": "2025-01-01"}, "invalidParameter"),
        ({"type": "playlist"}, "invalidParameter"),
        ({"videoDuration": "brief"}, "invalidParameter"),
    ],
)
def test_invalid_search_parameters_map_to_a_yvi_error(transport, params, reason):
    with pytest.raises(YviError) as caught:
        transport.send(_request("search", **params))
    assert caught.value.code == ErrorCode.INVALID_INPUT and caught.value.api_reason == reason


@pytest.mark.req("IR-10", "TQ-5")
def test_playlist_inserts_update_positions_and_counts_and_stay_local(transport):
    playlist = transport.send(_create())
    assert playlist["kind"] == "youtube#playlist" and playlist["id"] == "PLFIX000001"
    assert playlist["status"]["privacyStatus"] == "private"
    playlist_id = playlist["id"]
    first = transport.send(_add(playlist_id, VIDEO, None))
    second = transport.send(_add(playlist_id, OTHER_VIDEO, 0))
    assert [first["id"], second["id"]] == ["PIFIX000001", "PIFIX000002"]
    assert first["kind"] == second["kind"] == "youtube#playlistItem"

    items = transport.send(_request("playlistItems", playlistId=playlist_id))["items"]
    assert [item["contentDetails"]["videoId"] for item in items] == [OTHER_VIDEO, VIDEO]
    assert [item["snippet"]["position"] for item in items] == [0, 1]
    updated = transport.send(_request("playlists", mine="true"))["items"][0]
    assert updated["contentDetails"]["itemCount"] == 2 and updated["etag"] != playlist["etag"]
    updated["snippet"]["title"] = "Mutated response"
    assert (
        transport.send(_request("playlists", id=playlist_id))["items"][0]["snippet"]["title"]
        == "Offline playlist"
    )
    assert FixtureTransport(fail={}).send(_request("playlists", id=playlist_id))["items"] == []


@pytest.mark.req("IR-10", "TQ-5")
def test_profiles_without_activity_or_a_channel():
    empty = FixtureTransport(profile="empty", fail={})
    assert empty.send(_request("channels", mine="true"))["items"]
    for call in (
        _request("videos", myRating="like"),
        _request("playlists", mine="true"),
        _request("subscriptions", mine="true"),
    ):
        assert empty.send(call)["items"] == []
    nochannel = FixtureTransport(profile="nochannel", fail={})
    assert nochannel.send(_request("channels", mine="true"))["items"] == []
    for call in (_create(), _add("PLSYNTH000001", VIDEO, 0)):
        with pytest.raises(YviError) as caught:
            nochannel.send(call)
        assert caught.value.code == ErrorCode.CHANNEL_REQUIRED
        assert caught.value.api_reason == "youtubeSignupRequired"
    with pytest.raises(ValueError, match="Unknown fixture profile"):
        FixtureTransport(profile="unknown", fail={})


@pytest.mark.req("IR-10", "TQ-5")
def test_failed_writes_do_not_change_the_playlist(transport):
    playlist_id = transport.send(_create(status="unlisted"))["id"]
    cases = [
        (_create(""), "invalidParameter"),
        (_create(status="bad"), "invalidParameter"),
        (ApiCall("playlists.insert", "POST", "/playlists"), "invalidParameter"),
        (ApiCall("playlistItems.insert", "POST", "/playlistItems"), "invalidParameter"),
        (_add(playlist_id, None, 0), "invalidParameter"),
        (_request("playlistItems", playlistId="missing"), "playlistNotFound"),
        (_add("missing", VIDEO, 0), "playlistNotFound"),
        (_add(f"UU{CHANNEL[2:]}", VIDEO, 0), "forbidden"),
        (_add(playlist_id, "DELETED0001", 0), "videoNotFound"),
        (_add(playlist_id, "PRIVATE0001", 0), "videoNotFound"),
        (_add(playlist_id, VIDEO, -1), "invalidParameter"),
        (_add(playlist_id, VIDEO, True), "invalidParameter"),
        (_add(playlist_id, VIDEO, 3), "invalidParameter"),
        (ApiCall("videos.insert", "POST", "/videos"), "invalidParameter"),
    ]
    for call, reason in cases:
        with pytest.raises(YviError) as caught:
            transport.send(call)
        assert caught.value.api_reason == reason
    assert transport.send(_request("playlistItems", playlistId=playlist_id))["items"] == []


@pytest.mark.req("IR-10", "TQ-5")
def test_env_rules_support_permanent_limited_and_field_scoped_errors(monkeypatch):
    monkeypatch.setenv(
        "YVI_FAIL",
        "search.list=quotaExceeded, videos.list=backendError:2, "
        "playlistItems.insert=videoNotFound@videoId=LA000000004",
    )
    fixture = FixtureTransport()
    for _ in range(2):
        with pytest.raises(YviError) as search_error:
            fixture.send(_request("search", q="linear algebra"))
        assert search_error.value.code == ErrorCode.QUOTA_EXCEEDED
        with pytest.raises(YviError) as read_error:
            fixture.send(_request("videos", id=VIDEO))
        assert (
            read_error.value.api_reason == "backendError" and read_error.value.details["http_status"] == 500
        )
    assert fixture.send(_request("videos", id=VIDEO))["items"]
    playlist = fixture.send(_create())["id"]
    with pytest.raises(YviError) as write_error:
        fixture.send(_add(playlist, "LA000000004", 0))
    assert write_error.value.code == ErrorCode.NOT_FOUND
    assert fixture.send(_add(playlist, VIDEO, 0))["id"] == "PIFIX000001"
    assert FixtureTransport(fail={}).send(_request("search", q="linear algebra"))["items"]


@pytest.mark.req("IR-10", "TQ-5")
def test_explicit_fault_rules_match_query_fields_and_count_only_matching_calls():
    fixture = FixtureTransport(
        fail={
            "videos.list": [
                {"reason": "rateLimitExceeded", "times": 1, "match": {"id": VIDEO}},
                {"reason": "backendError", "times": 1, "field": "id", "value": OTHER_VIDEO},
            ]
        }
    )
    assert fixture.send(_request("videos", id="LA000000003"))["items"]
    for video_id, code in ((OTHER_VIDEO, ErrorCode.UPSTREAM_ERROR), (VIDEO, ErrorCode.RATE_LIMITED)):
        with pytest.raises(YviError) as caught:
            fixture.send(_request("videos", id=video_id))
        assert caught.value.code == code
        assert fixture.send(_request("videos", id=video_id))["items"]


@pytest.mark.req("TQ-5")
@pytest.mark.parametrize(
    "spec",
    [
        "bad:times",
        42,
        {},
        {"reason": "backendError", "times": -1},
        {"reason": "backendError", "match": []},
        {"reason": "backendError", "field": "id"},
    ],
)
def test_invalid_explicit_fault_rules_fail_at_construction(spec):
    with pytest.raises(ValueError):
        FixtureTransport(fail={"videos.list": spec})


@pytest.mark.req("TQ-5")
def test_invalid_env_fault_rule_fails_at_construction(monkeypatch):
    monkeypatch.setenv("YVI_FAIL", "videos.list")
    with pytest.raises(ValueError, match="method=reason"):
        FixtureTransport()


@pytest.mark.req("NFR-SEC-5", "TQ-5")
def test_fixture_write_does_not_mutate_the_supplied_corpus_or_package():
    resource = files("yvi_mcp").joinpath("data", "corpus.json")
    original = resource.read_bytes()
    corpus = json.loads(original)
    fixture = FixtureTransport(corpus=corpus, fail={})
    fixture.send(_create())
    assert "PLFIX000001" not in corpus["playlists"]
    assert resource.read_bytes() == original
