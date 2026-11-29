"""FR-3 recommendations over the provider, fixture transport, and quota ledger."""

import json
from collections import Counter
from datetime import UTC, datetime
from importlib.resources import files

import pytest

from yvi_mcp.errors import ErrorCode, YviError
from yvi_mcp.models import SearchHit, Video
from yvi_mcp.providers.base import FixedClock
from yvi_mcp.providers.fake import FakeYouTubeProvider
from yvi_mcp.server.context import build_context
from yvi_mcp.services.recommendations import recommend_videos
from yvi_mcp.transports.fixture import FixtureTransport

_NOW = datetime(2026, 11, 27, tzinfo=UTC)


class RecordingFixture(FixtureTransport):
    def __init__(self, *, corpus=None, fail=None):
        super().__init__(corpus=corpus, fail=fail or {})
        self.calls = []

    def send(self, call):
        self.calls.append(call)
        return super().send(call)


def _ctx(settings, transport=None):
    return build_context(settings, FixedClock(_NOW), base_transport=transport)


def _corpus():
    return json.loads(files("yvi_mcp").joinpath("data", "corpus.json").read_text(encoding="utf-8"))


@pytest.mark.req("FR-3.1", "FR-3.2", "FR-3.3", "FR-3.4", "FR-3.5", "FR-3.6", "NFR-PERF-6", "NFR-QUAL-8")
def test_default_profile_is_explained_and_stays_within_quota(settings_fixture):
    corpus = _corpus()
    transport = RecordingFixture(corpus=corpus)
    ctx = _ctx(settings_fixture, transport)
    result = recommend_videos(ctx)

    profile = corpus["me"]["default"]
    playlist_ids = profile["playlist_ids"]
    saved = {
        item["contentDetails"]["videoId"]
        for playlist_id in playlist_ids
        for item in corpus["playlist_items"][playlist_id]
    }
    known_ids = saved | set(profile["liked_video_ids"])
    assert result.profile_counts == {"likes": 40, "subscriptions": 8, "playlists": 3, "playlist_items": 36}
    assert not result.cold_start and len(result.items) == 10
    assert len({item.video.id for item in result.items}) == 10
    assert known_ids.isdisjoint(item.video.id for item in result.items)
    assert max(Counter(item.video.channel_id for item in result.items).values()) <= 2
    assert len({item.video.category_id for item in result.items if item.video.category_id}) >= 2
    assert [item.rank for item in result.items] == list(range(1, 11))
    assert all(item.reasons and 0 <= item.score <= 1 for item in result.items)
    assert any("you liked" in reason for item in result.items for reason in item.reasons)
    assert any("you subscribe to" in reason for item in result.items for reason in item.reasons)
    assert any("your playlist" in reason for item in result.items for reason in item.reasons)
    assert ctx.ledger.usage() == {"search": 3, "units": 14}

    recent = sorted(profile["subscriptions"], key=lambda sub: sub["snippet"]["publishedAt"], reverse=True)[:5]
    upload_ids = [f"UU{sub['snippet']['resourceId']['channelId'][2:]}" for sub in recent]
    upload_requests = [
        call.params
        for call in transport.calls
        if call.api_method == "playlistItems.list" and call.params["playlistId"].startswith("UU")
    ]
    assert [params["playlistId"] for params in upload_requests] == upload_ids
    assert {params["maxResults"] for params in upload_requests} == {"10"}
    assert recommend_videos(ctx) == result


@pytest.mark.req("FR-3.1", "FR-3.3", "FR-3.7")
def test_sources_and_filters_are_passed_through(settings_fixture):
    transport = RecordingFixture()
    result = recommend_videos(
        _ctx(settings_fixture, transport),
        max_results=4,
        include_sources=("subscriptions", "playlists"),
        max_duration_minutes=14,
        topic_focus="Python",
        language="English",
    )

    assert len(result.items) == 4
    assert all(item.video.duration_s <= 14 * 60 for item in result.items)
    assert all(
        (item.video.default_audio_language or item.video.default_language).startswith("en")
        for item in result.items
    )
    assert result.profile_counts["likes"] == 0
    assert not any("myRating" in call.params for call in transport.calls)
    searches = [call.params for call in transport.calls if call.api_method == "search.list"]
    assert len(searches) == 3
    assert all(params["q"].endswith(" Python") and params["relevanceLanguage"] == "en" for params in searches)


@pytest.mark.req("FR-3.1", "FR-3.2", "FR-3.8")
def test_configurable_caps_count_items_without_counting_playlists_twice(settings_fixture):
    ctx = _ctx(settings_fixture)
    ctx.weights["recommend"].update(
        max_likes=2, max_subscriptions=0, max_playlists=1, max_playlist_items=2, likes_position_half=0
    )
    result = recommend_videos(ctx)

    assert result.profile_counts == {"likes": 2, "subscriptions": 0, "playlists": 1, "playlist_items": 2}
    assert result.cold_start and result.items == [] and "search_videos" in result.summary
    assert ctx.ledger.usage()["search"] == 0


@pytest.mark.req("FR-3.1", "FR-3.8")
@pytest.mark.parametrize(("user", "params"), [("empty", {}), ("default", {"include_sources": ()})])
def test_cold_start_skips_candidate_search(settings_fixture, user, params):
    ctx = _ctx(settings_fixture.model_copy(update={"fixture_user": user}))
    result = recommend_videos(ctx, **params)

    assert result.cold_start and result.items == [] and not any(result.profile_counts.values())
    assert "search_videos" in result.summary
    assert ctx.ledger.usage()["search"] == 0
    if params:
        assert ctx.ledger.usage()["units"] == 0


@pytest.mark.req("FR-3.1", "FR-6.3")
@pytest.mark.parametrize("auth", ["none", "expired"])
def test_read_auth_required_before_using_user_data(settings_fixture, auth):
    ctx = _ctx(settings_fixture.model_copy(update={"fixture_auth": auth}))

    with pytest.raises(YviError) as caught:
        recommend_videos(ctx)
    assert caught.value.code == ErrorCode.AUTH_REQUIRED
    assert ctx.ledger.usage() == {"search": 0, "units": 0}


@pytest.mark.req("FR-3.1", "FR-3.6", "NFR-QUAL-3")
@pytest.mark.parametrize(
    ("fail", "count", "warning"),
    [
        ({"playlists.list": "backendError"}, 0, "Your playlists could not be loaded."),
        (
            {"playlistItems.list": "forbidden@playlistId=PLSYNTH000001"},
            24,
            "Some saved playlist items could not be loaded.",
        ),
    ],
)
def test_partial_profile_failure_returns_recommendations(settings_fixture, fail, count, warning):
    result = recommend_videos(_ctx(settings_fixture, RecordingFixture(fail=fail)))
    assert not result.cold_start and result.items and warning in result.warnings
    assert result.profile_counts["playlist_items"] == count
    assert result.profile_counts["likes"] == 40
    assert all(item.reasons for item in result.items)


@pytest.mark.req("FR-3.1", "FR-6.3", "NFR-PERF-6")
@pytest.mark.parametrize(
    ("reason", "expected"),
    [("authError", ErrorCode.AUTH_REQUIRED), ("quotaExceeded", ErrorCode.QUOTA_EXCEEDED)],
)
def test_auth_and_exhausted_quota_are_not_partial_profile_failures(settings_fixture, reason, expected):
    transport = RecordingFixture(fail={"videos.list": f"{reason}@myRating=like"})
    with pytest.raises(YviError) as caught:
        recommend_videos(_ctx(settings_fixture, transport))
    assert caught.value.code == expected
    assert len(transport.calls) == 1


@pytest.mark.req("FR-3.7")
@pytest.mark.parametrize(
    "params",
    [
        {"max_results": 0},
        {"max_results": 51},
        {"max_results": True},
        {"max_duration_minutes": float("nan")},
        {"max_duration_minutes": 0},
        {"include_sources": ("watch_history",)},
        {"language": "made up"},
    ],
)
def test_invalid_preferences_do_not_spend_quota(settings_fixture, params):
    ctx = _ctx(settings_fixture)
    with pytest.raises(YviError) as caught:
        recommend_videos(ctx, **params)
    assert caught.value.code == ErrorCode.INVALID_INPUT
    assert ctx.ledger.usage() == {"search": 0, "units": 0}


@pytest.mark.req("FR-3.7", "FR-3.8")
def test_no_matching_candidates_is_distinct_from_cold_start(settings_fixture):
    result = recommend_videos(_ctx(settings_fixture), max_duration_minutes=0.001)
    assert not result.cold_start and result.items == []
    assert "Only 0 of 10 requested results qualified." in result.warnings


@pytest.mark.req("FR-3.4", "FR-3.5", "FR-3.6")
def test_category_diversity_replaces_the_tail_and_preserves_channel_limit(settings_fixture):
    seed = Video(
        id="SEED0000001",
        title="Algebra matrix proof",
        channel_id="seed-channel",
        channel_title="Math",
        published_at=_NOW,
        duration_s=600,
        category_id="27",
    )
    liked = [seed.model_copy(update={"id": f"SEED{number:07d}"}) for number in range(1, 6)]
    candidates = [
        seed.model_copy(update={"id": f"VIDE{number:07d}", "channel_id": channel, "category_id": category})
        for number, channel, category in [
            (1, "channel-a", "27"),
            (2, "channel-a", "27"),
            (3, "channel-a", "27"),
            (4, "channel-b", "27"),
            (5, "channel-a", "28"),
            (6, "channel-b", "28"),
        ]
    ]
    hits = [
        SearchHit(kind="video", id=video.id, title=video.title, channel_id=video.channel_id, rank=rank)
        for rank, video in enumerate([seed, *candidates], 1)
    ]
    ctx = _ctx(settings_fixture)
    ctx.provider = FakeYouTubeProvider(
        videos=[seed, *candidates],
        liked=liked,
        search_results={"algebra matrix proof": hits},
    )

    result = recommend_videos(ctx, max_results=3, include_sources=("likes",))
    assert [item.video.id for item in result.items] == ["VIDE0000001", "VIDE0000002", "VIDE0000006"]
    assert {item.video.category_id for item in result.items} == {"27", "28"}
    assert [item.score for item in result.items] == pytest.approx([1.0, 1.0, 0.8])
    assert all("Algebra matrix proof" in item.reasons[0] for item in result.items)

    single = recommend_videos(ctx, max_results=1, include_sources=("likes",))
    assert [item.video.id for item in single.items] == ["VIDE0000001"]
