"""FR-4 engagement analytics through the provider, fixture transport and quota ledger."""

import json
from collections import Counter
from datetime import UTC, date, datetime
from importlib.resources import files
from statistics import mean, median

import pytest

from yvi_mcp.config import Settings
from yvi_mcp.errors import ErrorCode, YviError
from yvi_mcp.providers.base import FixedClock
from yvi_mcp.server.context import build_context
from yvi_mcp.services.engagement import analyse_engagement
from yvi_mcp.transports.fixture import FixtureTransport

_NOW = datetime(2026, 11, 29, tzinfo=UTC)


class RecordingFixture(FixtureTransport):
    def __init__(self, corpus=None, *, fail=None):
        super().__init__(corpus=corpus, fail=fail or {})
        self.calls = []

    def send(self, call):
        self.calls.append(call)
        return super().send(call)


def _corpus():
    return json.loads(files("yvi_mcp").joinpath("data", "corpus.json").read_text(encoding="utf-8"))


def _context(settings, transport=None):
    return build_context(settings, FixedClock(_NOW), base_transport=transport)


@pytest.mark.req("FR-4.1", "FR-4.2", "FR-4.3", "FR-4.6", "FR-4.7", "AS-5", "NFR-PERF-6")
def test_default_aggregates_match_independent_fixture_counts(settings_fixture):
    corpus = _corpus()
    ctx = _context(settings_fixture, RecordingFixture(corpus))
    database = ctx.ledger.conn
    table_names = "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
    tables_before = database.execute(table_names).fetchall()
    bucket_state_before = database.execute("SELECT * FROM bucket_state").fetchall()
    files_before = set(settings_fixture.data_dir.iterdir())

    result = analyse_engagement(ctx, top_k=3)

    profile = corpus["me"]["default"]
    saved = [item for pid in profile["playlist_ids"] for item in corpus["playlist_items"][pid]]
    watched = [
        corpus["videos"][vid]
        for vid in [*profile["liked_video_ids"], *(item["contentDetails"]["videoId"] for item in saved)]
    ]
    channels = Counter(video["snippet"]["channelId"] for video in watched)
    top = sorted(channels.items(), key=lambda row: (-row[1], row[0]))[:3]
    assert [(row.channel_id, row.count) for row in result.top_channels] == top
    assert [row.share for row in result.top_channels] == pytest.approx(
        [count / len(watched) for _, count in top]
    )
    categories = Counter(
        video["snippet"]["categoryId"] for video in watched if "categoryId" in video["snippet"]
    )
    assert {row.category_id: row.count for row in result.top_categories} == categories
    assert all(
        row.name == corpus["categories"][row.category_id]["snippet"]["title"] for row in result.top_categories
    )
    assert sum(row.percent for row in result.top_categories) == pytest.approx(100)
    topics = Counter(
        topic for video in watched for topic in set(video.get("topicDetails", {}).get("topicCategories", ()))
    )
    assert {row.topic: row.count for row in result.topic_categories} == topics
    assert result.sample_sizes == {
        "likes": 40,
        "subscriptions": 8,
        "playlists": 3,
        "playlist_items": 36,
        "videos_with_metadata": 76,
    }
    assert result.caps_applied == [] and result.warnings == []

    timestamp_bases = {line.source: line for line in result.trends}
    assert {source: line.timestamp_basis for source, line in timestamp_bases.items()} == {
        "likes": "video_published_at",
        "subscriptions": "subscribed_at",
        "playlist_items": "added_at",
    }
    for source, series in timestamp_bases.items():
        assert series.granularity == "month"
        assert series.labels == sorted(series.labels)
        assert len(series.labels) == len(series.values)
        assert sum(series.values) == result.sample_sizes[source]

    assert ctx.ledger.usage()["search"] == 0
    assert 0 < ctx.ledger.usage()["units"] <= 50
    assert database.execute(table_names).fetchall() == tables_before
    assert database.execute("SELECT * FROM bucket_state").fetchall() == bucket_state_before
    assert set(settings_fixture.data_dir.iterdir()) == files_before


@pytest.mark.req("FR-4.3", "FR-4.4", "FR-4.6", "AS-5")
def test_duration_boundaries_shorts_and_weekly_series(settings_fixture):
    corpus = _corpus()
    seconds = [60, 61, 239, 240, 600, 1200, 2400, 3600, 3601]
    profile = corpus["me"]["default"]
    profile["liked_video_ids"] = profile["liked_video_ids"][: len(seconds)]
    for vid, duration in zip(profile["liked_video_ids"], seconds, strict=True):
        video = corpus["videos"][vid]
        video["contentDetails"]["duration"] = f"PT{duration}S"
        video["snippet"]["publishedAt"] = "2025-12-29T00:00:00Z"
    transport = RecordingFixture(corpus)
    result = analyse_engagement(
        _context(settings_fixture, transport), include_sources=("likes",), granularity="week"
    )

    assert result.duration.histogram.labels == ["<4", "4–10", "10–20", "20–40", "40–60", ">60"]
    assert result.duration.histogram.values == [3, 1, 1, 1, 2, 1]
    assert result.duration.median_s == median(seconds)
    assert result.duration.mean_s == pytest.approx(mean(seconds))
    assert result.duration.shorts_share == pytest.approx(1 / len(seconds))
    (series,) = result.trends
    assert series.timestamp_basis == "video_published_at"
    assert series.labels == ["2026-W01"] and series.values == [len(seconds)]
    assert result.comparison is None
    assert not {"playlists.list", "playlistItems.list", "subscriptions.list"} & {
        call.api_method for call in transport.calls
    }


@pytest.mark.req("FR-4.1", "FR-4.2", "FR-4.3", "FR-4.5", "AS-5")
def test_comparison_uses_inclusive_ranges_and_each_sources_timestamp(settings_fixture):
    corpus = _corpus()
    profile = corpus["me"]["default"]
    first, second, third = profile["liked_video_ids"][:3]
    profile["liked_video_ids"] = [first, second, third]
    playlist_id = profile["playlist_ids"][0]
    profile["playlist_ids"] = [playlist_id]
    profile["subscriptions"] = profile["subscriptions"][:2]
    saved = corpus["playlist_items"][playlist_id][:2]
    corpus["playlist_items"][playlist_id] = saved
    for item, day in zip(saved, ("2026-01-01", "2026-02-28"), strict=True):
        item["snippet"]["publishedAt"] = f"{day}T23:59:59Z"
    for sub, day in zip(profile["subscriptions"], ("2026-01-01", "2026-02-01"), strict=True):
        sub["snippet"]["publishedAt"] = f"{day}T00:00:00Z"

    saved_a, saved_b = (item["contentDetails"]["videoId"] for item in saved)
    channel_a = corpus["videos"][first]["snippet"]["channelId"]
    channel_b = corpus["videos"][second]["snippet"]["channelId"]
    for vid, day, duration, category, channel in (
        (first, "2026-01-31", 60, "27", channel_a),
        (second, "2026-02-01", 300, "28", channel_b),
        (third, "2026-02-28", 600, "28", channel_b),
        (saved_a, "2020-01-01", 240, "27", channel_a),
        (saved_b, "2020-01-01", 900, "27", channel_b),
    ):
        video = corpus["videos"][vid]
        video["snippet"].update(publishedAt=f"{day}T12:00:00Z", channelId=channel, categoryId=category)
        video["contentDetails"]["duration"] = f"PT{duration}S"

    result = analyse_engagement(
        _context(settings_fixture, RecordingFixture(corpus)),
        period_a_start=date(2026, 1, 1),
        period_a_end="2026-01-31",
        period_b_start="2026-02-01",
        period_b_end="2026-02-28",
    )
    comparison = result.comparison
    assert comparison.volume_delta == 1
    assert comparison.median_duration_delta_s == 450
    assert [(row.channel_id, row.count) for row in comparison.top_channels_a] == [(channel_a, 2)]
    assert [(row.channel_id, row.count) for row in comparison.top_channels_b] == [(channel_b, 3)]
    education = corpus["categories"]["27"]["snippet"]["title"]
    science = corpus["categories"]["28"]["snippet"]["title"]
    assert comparison.category_share_delta == pytest.approx({education: -200 / 3, science: 200 / 3})
    assert {series.source: series.values for series in result.trends} == {
        "likes": [1, 2],
        "subscriptions": [1, 1],
        "playlist_items": [1, 1],
    }
    assert all(series.labels == ["2026-01", "2026-02"] for series in result.trends)


@pytest.mark.req("FR-4.1", "FR-4.5")
@pytest.mark.parametrize(
    "params",
    [
        {"period_a_start": "2026-01-02", "period_a_end": "2026-01-01"},
        {"period_a_start": "2026-02-30", "period_a_end": "2026-03-01"},
        {"period_b_end": "2026-01-01"},
        {"granularity": "day"},
        {"top_k": 0},
        {"top_k": 51},
        {"include_sources": ("history",)},
    ],
)
def test_invalid_options_cost_no_quota(settings_fixture, params):
    ctx = _context(settings_fixture)
    with pytest.raises(YviError) as caught:
        analyse_engagement(ctx, **params)
    assert caught.value.code == ErrorCode.INVALID_INPUT
    assert ctx.ledger.usage() == {"search": 0, "units": 0}


@pytest.mark.req("FR-4.3", "FR-4.4", "FR-4.5", "FR-4.6")
def test_empty_profile_yields_empty_series_and_unknown_duration(settings_fixture):
    ctx = _context(settings_fixture.model_copy(update={"fixture_user": "empty"}))
    result = analyse_engagement(
        ctx,
        period_a_start="2025-01-01",
        period_a_end="2025-01-01",
        period_b_start="2026-01-01",
        period_b_end="2026-01-01",
    )
    assert all(not count for count in result.sample_sizes.values())
    assert all(not series.values and series.timestamp_basis for series in result.trends)
    assert result.duration.histogram.values == [0] * 6
    assert result.duration.median_s is result.duration.mean_s is result.duration.shorts_share is None
    assert result.comparison.volume_delta == 0 and result.comparison.median_duration_delta_s is None


@pytest.mark.req("FR-4.6", "NFR-QUAL-3")
def test_unavailable_playlist_and_category_listing_degrade_gracefully(settings_fixture):
    transport = RecordingFixture(
        fail={"playlists.list": "backendError", "videoCategories.list": "backendError"}
    )
    result = analyse_engagement(_context(settings_fixture, transport))
    assert result.sample_sizes["playlist_items"] == 0
    assert result.top_channels and result.duration.median_s
    assert result.warnings == ["Your playlists could not be loaded.", "Category names could not be loaded."]
    assert all(category.name == f"Category {category.category_id}" for category in result.top_categories)
    assert sum(call.api_method == "videoCategories.list" for call in transport.calls) == 1


@pytest.mark.req("FR-4.6", "FR-6.3")
def test_signed_out_accounts_are_rejected_without_reading_sources(settings_fixture):
    ctx = _context(settings_fixture.model_copy(update={"fixture_auth": "none"}))
    with pytest.raises(YviError) as caught:
        analyse_engagement(ctx)
    assert caught.value.code == ErrorCode.AUTH_REQUIRED
    assert ctx.ledger.usage() == {"search": 0, "units": 0}


@pytest.mark.req("FR-4.6", "NFR-PERF-6")
def test_full_source_and_batch_caps_stay_within_50_units(settings_fixture):
    corpus = _corpus()
    profile = corpus["me"]["default"]
    template_video = corpus["videos"][profile["liked_video_ids"][0]]
    template_playlist = corpus["playlists"][profile["playlist_ids"][0]]
    profile["subscriptions"] = [profile["subscriptions"][0]] * 201
    profile["liked_video_ids"] = [f"EG{i:09d}" for i in range(201)]
    profile["playlist_ids"] = [f"PLEG{index:02d}" for index in range(21)]
    for vid in profile["liked_video_ids"]:
        corpus["videos"][vid] = {**template_video, "id": vid}
    for index, playlist_id in enumerate(profile["playlist_ids"]):
        corpus["playlists"][playlist_id] = {**template_playlist, "id": playlist_id}
        items = []
        for position in range(51):
            vid = f"EG{201 + index * 51 + position:09d}"
            corpus["videos"][vid] = {**template_video, "id": vid}
            items.append({"id": f"{playlist_id}_{position}", "contentDetails": {"videoId": vid}})
        corpus["playlist_items"][playlist_id] = items

    transport = RecordingFixture(corpus)
    ctx = _context(settings_fixture, transport)
    result = analyse_engagement(ctx)
    assert result.sample_sizes == {
        "likes": 200,
        "subscriptions": 200,
        "playlists": 20,
        "playlist_items": 1000,
        "videos_with_metadata": 1000,
    }
    assert set(result.caps_applied) == {
        "likes",
        "subscriptions",
        "playlists",
        "playlist_items",
        "video_metadata",
    }
    batches = [call.params["id"].split(",") for call in transport.calls if "id" in call.params]
    assert len(batches) == 20 and all(len(batch) == 50 for batch in batches)
    assert ctx.ledger.usage() == {"search": 0, "units": 50}


@pytest.mark.req("CON-9", "NFR-PERF-3", "NFR-PERF-6")
def test_big_profile_selected_by_env_supplies_1000_video_observations(settings_fixture, monkeypatch):
    monkeypatch.setenv("YVI_FIXTURE_USER", "big")
    settings = Settings(_env_file=None, mode="fixture", data_dir=settings_fixture.data_dir / "big")
    ctx = _context(settings)
    result = analyse_engagement(ctx)

    assert result.sample_sizes == {
        "likes": 200,
        "subscriptions": 0,
        "playlists": 16,
        "playlist_items": 800,
        "videos_with_metadata": 1000,
    }
    assert sum(result.duration.histogram.values) == 1000
    assert "video_metadata" not in result.caps_applied
    assert ctx.ledger.usage() == {"search": 0, "units": 43}
    assert _context(settings_fixture).provider.videos(["BG000000001"]) == []
