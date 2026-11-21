"""FR-1 service through the production provider and an offline fixture transport."""

from collections import Counter
from datetime import UTC, date, datetime

import pytest

from yvi_mcp.errors import ErrorCode, YviError
from yvi_mcp.models import SearchHit, Video
from yvi_mcp.providers.base import FixedClock
from yvi_mcp.providers.fake import FakeYouTubeProvider
from yvi_mcp.server.context import build_context
from yvi_mcp.services.similar_videos import find_similar_videos
from yvi_mcp.transports.fixture import FixtureTransport

SEED = "LA000000001"
SEED_CHANNEL = f"UCLA{1:020d}"
FIXTURE_TIME = datetime(2026, 11, 20, 6, tzinfo=UTC)


@pytest.fixture
def fixture_ctx(settings_fixture):
    return build_context(settings_fixture, FixedClock(FIXTURE_TIME))


class RecordingFixture(FixtureTransport):
    def __init__(self, *, fail=None):
        super().__init__(fail=fail or {})
        self.calls = []

    def send(self, call):
        self.calls.append(call)
        return super().send(call)


def _search_hit(video_id):
    return {"id": {"kind": "youtube#video", "videoId": video_id}, "snippet": {"title": video_id}}


@pytest.mark.req("FR-1.1", "FR-1.2", "FR-1.5", "FR-1.6", "FR-1.7", "NFR-PERF-6", "NFR-QUAL-8")
def test_top_five_are_deterministic_linear_algebra_results(fixture_ctx):
    first = find_similar_videos(fixture_ctx, f"https://youtu.be/{SEED}?t=30", max_results=5)
    assert first.seed.id == SEED and not first.limited_metadata
    assert len(first.items) == 5
    assert all(item.video.id.startswith("LA") and item.video.id != SEED for item in first.items)
    assert [item.rank for item in first.items] == list(range(1, 6))
    assert [(item.score, item.video.id) for item in first.items] == sorted(
        ((item.score, item.video.id) for item in first.items), key=lambda item: (-item[0], item[1])
    )
    assert all(
        0 <= item.score <= 1 and item.video.url and 1 <= len(item.reasons) <= 3 for item in first.items
    )
    by_channel = Counter(item.video.channel_id for item in first.items)
    assert all(count <= 3 for count in by_channel.values())
    assert fixture_ctx.ledger.usage() == {"search": 3, "units": 4}
    second = find_similar_videos(fixture_ctx, SEED, max_results=5)
    assert second == first


@pytest.mark.req("FR-1.1", "FR-1.4", "FR-1.5")
def test_excluding_seed_channel_and_other_channels(fixture_ctx):
    excluded = f"UCLA{2:020d}"
    result = find_similar_videos(
        fixture_ctx, SEED, max_results=20, exclude_channel_ids=[excluded], same_channel_allowed=False
    )
    assert result.items
    assert all(item.video.channel_id not in {excluded, SEED_CHANNEL} for item in result.items)
    assert max(Counter(item.video.channel_id for item in result.items).values()) <= 3
    assert fixture_ctx.ledger.usage()["units"] <= 10


@pytest.mark.req("FR-1.1", "FR-1.4")
@pytest.mark.parametrize("after", ["2024-01-01", date(2024, 1, 1), datetime(2024, 1, 1)])
def test_filters_duration_language_and_date_even_for_recent_uploads(fixture_ctx, after):
    result = find_similar_videos(
        fixture_ctx, SEED, max_results=30, max_duration_minutes=20, language="English", published_after=after
    )
    assert result.items and any(item.video.channel_id == SEED_CHANNEL for item in result.items)
    assert {item.video.id for item in result.items}.isdisjoint({"LA000000004", "LA000000025"})
    for item in result.items:
        video = item.video
        assert 0 < video.duration_s <= 1200
        assert video.default_audio_language == "en"
        assert video.published_at >= datetime(2024, 1, 1, tzinfo=UTC)


@pytest.mark.req("FR-1.1", "FR-1.2", "FR-1.4")
def test_explicit_two_letter_language_is_passed_to_provider(settings_fixture):
    transport = RecordingFixture()
    ctx = build_context(settings_fixture, FixedClock(FIXTURE_TIME), base_transport=transport)
    result = find_similar_videos(ctx, SEED, language="ru-RU")
    searches = [call for call in transport.calls if call.api_method == "search.list"]
    assert searches and all(call.params["relevanceLanguage"] == "ru" for call in searches)
    assert result.items == []


@pytest.mark.req("FR-1.4")
def test_seed_duplicates_and_unavailable_candidates_are_excluded(settings_fixture, monkeypatch):
    transport = RecordingFixture()
    original = transport.send
    candidate_ids = [
        SEED,
        "LA000000003",
        "LA000000003",
        "PRIVATE0001",
        "DELETED0001",
        "LIVENOW0001",
        "UPCOMNG0001",
        "NOEMBED0001",
    ]

    def send(call):
        if call.api_method == "search.list":
            return {"items": [_search_hit(video_id) for video_id in candidate_ids]}
        return original(call)

    monkeypatch.setattr(transport, "send", send)
    ctx = build_context(settings_fixture, FixedClock(FIXTURE_TIME), base_transport=transport)
    result = find_similar_videos(ctx, SEED, max_results=50, same_channel_allowed=False)
    assert [item.video.id for item in result.items] == ["LA000000003"]
    assert result.candidates_considered == len(set(candidate_ids) - {SEED})


@pytest.mark.req("FR-1.8", "FR-1.9", "AS-4")
def test_sparse_seed_warns_and_returns_only_qualified_results(fixture_ctx):
    requested = 10
    result = find_similar_videos(fixture_ctx, "NOTAGS00001", max_results=requested)
    assert result.limited_metadata
    assert 0 < len(result.items) < requested
    assert any("Limited seed metadata" in warning for warning in result.warnings)
    assert any(f"Only {len(result.items)} of {requested}" in warning for warning in result.warnings)
    assert len(result.items) == len({item.video.id for item in result.items})


@pytest.mark.req("FR-1.1", "FR-1.2", "NFR-PERF-6")
@pytest.mark.parametrize(
    ("ref", "kwargs"),
    [
        ("https://invalid.test/watch?v=LA000000001", {}),
        (SEED, {"max_results": 51}),
        (SEED, {"max_results": False}),
        (SEED, {"max_duration_minutes": 0}),
        (SEED, {"max_duration_minutes": float("nan")}),
        (SEED, {"language": "unknown language"}),
        (SEED, {"published_after": "bad date"}),
    ],
)
def test_invalid_inputs_spend_no_quota(fixture_ctx, ref, kwargs):
    with pytest.raises(YviError) as caught:
        find_similar_videos(fixture_ctx, ref, **kwargs)
    assert caught.value.code == ErrorCode.INVALID_INPUT
    assert fixture_ctx.ledger.conn.execute("SELECT COUNT(*) FROM ledger").fetchone()[0] == 0


@pytest.mark.req("FR-1.1", "FR-1.2", "FR-1.4")
@pytest.mark.parametrize(
    ("video_id", "code"),
    [
        ("PRIVATE0001", ErrorCode.NOT_FOUND),
        ("DELETED0001", ErrorCode.NOT_FOUND),
        ("NOEMBED0001", ErrorCode.UNAVAILABLE),
    ],
)
def test_missing_private_or_unavailable_seeds_stop_before_search(fixture_ctx, video_id, code):
    with pytest.raises(YviError) as caught:
        find_similar_videos(fixture_ctx, video_id)
    assert caught.value.code == code
    assert fixture_ctx.ledger.usage() == {"search": 0, "units": 1}


@pytest.mark.req("FR-1.2", "NFR-PERF-6")
def test_saturated_search_and_uploads_cap_the_pool_at_150(settings_fixture, monkeypatch):
    transport = FixtureTransport(fail={})
    original = transport.send
    search_limits = []
    upload_limits = []

    def send(call):
        if call.api_method == "search.list":
            limit = int(call.params["maxResults"])
            start = sum(search_limits)
            search_limits.append(limit)
            return {"items": [_search_hit(f"ZZ{index:09d}") for index in range(start, start + limit)]}
        if call.api_method == "playlistItems.list":
            limit = int(call.params["maxResults"])
            upload_limits.append(limit)
            return {"items": [{"contentDetails": {"videoId": f"UP{index:09d}"}} for index in range(limit)]}
        return original(call)

    monkeypatch.setattr(transport, "send", send)
    ctx = build_context(settings_fixture, FixedClock(FIXTURE_TIME), base_transport=transport)
    result = find_similar_videos(ctx, SEED)
    assert search_limits == [50, 50, 40] and upload_limits == [10]
    assert result.candidates_considered == 150
    assert result.items == []
    assert ctx.ledger.usage() == {"search": 3, "units": 6}


@pytest.mark.req("FR-1.2", "FR-1.6", "NFR-PERF-6")
def test_optional_uploads_and_categories_still_allow_rankings(settings_fixture):
    transport = RecordingFixture(
        fail={"playlistItems.list": "playlistNotFound", "videoCategories.list": "backendError"}
    )
    ctx = build_context(settings_fixture, FixedClock(FIXTURE_TIME), base_transport=transport)
    result = find_similar_videos(ctx, SEED, max_results=5)
    assert len(result.items) == 5
    assert all(item.video.category_name is None and item.reasons for item in result.items)
    assert [call.api_method for call in transport.calls].count("videoCategories.list") == 1
    assert ctx.ledger.usage()["units"] <= 10


@pytest.mark.req("FR-1.7")
def test_equal_scores_are_ordered_by_video_id(fixture_ctx):
    video = Video(
        id=SEED,
        title="Matrix",
        channel_id=SEED_CHANNEL,
        channel_title="Linear Algebra Lab",
        published_at=FIXTURE_TIME,
        duration_s=600,
        category_id=None,
    )
    late, early = (
        video.model_copy(update={"id": "LA000000009"}),
        video.model_copy(update={"id": "LA000000002"}),
    )
    hits = [
        SearchHit(kind="video", id=v.id, title=v.title, channel_id=v.channel_id, rank=i)
        for i, v in enumerate([late, early], start=1)
    ]
    fixture_ctx.provider = FakeYouTubeProvider(videos=[video, late, early], search_results={"matrix": hits})
    result = find_similar_videos(fixture_ctx, SEED, max_results=2)
    assert result.items[0].score == result.items[1].score
    assert [item.video.id for item in result.items] == [early.id, late.id]
    assert fixture_ctx.provider.call_count("search") == 1
