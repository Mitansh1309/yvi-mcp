"""FR-2 channel ranking through the real provider and fixture transport."""

import json
from copy import deepcopy
from datetime import UTC, datetime
from importlib.resources import files

import pytest

from yvi_mcp.errors import ErrorCode, YviError
from yvi_mcp.providers.base import FixedClock
from yvi_mcp.server.context import build_context
from yvi_mcp.services.similar_channels import _profile, find_similar_channels
from yvi_mcp.services.similarity import category_distribution, median_duration
from yvi_mcp.transports.fixture import FixtureTransport

SEED = f"UCLA{1:020d}"
ALTERNATES = {f"UCLA{number:020d}" for number in (2, 3)}
PASTA = f"UCPC{1:020d}"
FIXTURE_TIME = datetime(2026, 11, 20, 6, tzinfo=UTC)


class RecordingFixture(FixtureTransport):
    def __init__(self, corpus=None, *, fail=None):
        super().__init__(corpus=corpus, fail=fail or {})
        self.calls = []

    def send(self, call):
        self.calls.append(call)
        return super().send(call)


def _context(settings, *, transport=None):
    return build_context(settings, FixedClock(FIXTURE_TIME), base_transport=transport)


def _corpus():
    return json.loads(files("yvi_mcp").joinpath("data", "corpus.json").read_text(encoding="utf-8"))


@pytest.mark.req("FR-2.2", "FR-2.3", "FR-2.4", "FR-2.6", "NFR-PERF-6", "NFR-QUAL-8")
def test_linear_algebra_seed_returns_two_related_channels_with_reasons(settings_fixture):
    ctx = _context(settings_fixture)
    result = find_similar_channels(ctx, "@la_channel1", max_results=2)
    assert result.seed.id == SEED and result.seed.url.endswith(SEED)
    assert {item.channel.id for item in result.items} == ALTERNATES
    assert [item.rank for item in result.items] == [1, 2]
    assert result.items[0].score >= result.items[1].score
    assert all(0 <= item.score <= 1 and item.reasons and item.channel.url for item in result.items)
    assert all(item.channel.video_count is not None for item in result.items)
    assert ctx.ledger.usage() == {"search": 3, "units": 9}
    assert find_similar_channels(ctx, "@la_channel1", max_results=2) == result


@pytest.mark.req("FR-2.1", "FR-2.3", "NFR-PERF-6")
@pytest.mark.parametrize(
    ("ref", "custom"),
    [
        (SEED, False),
        (f"https://www.youtube.com/channel/{SEED}", False),
        ("https://www.youtube.com/@la_channel1", False),
        ("https://www.youtube.com/user/la_channel1", False),
        ("https://www.youtube.com/c/linear-algebra", True),
    ],
)
def test_supported_channel_references_and_search_budget(settings_fixture, ref, custom):
    transport = RecordingFixture()
    ctx = _context(settings_fixture, transport=transport)
    result = find_similar_channels(ctx, ref, max_results=2)
    assert result.seed.id == SEED and {item.channel.id for item in result.items} == ALTERNATES
    searches = [call.params for call in transport.calls if call.api_method == "search.list"]
    expected = [("channel", "25"), ("video", "50"), ("video", "50")]
    if custom:
        expected = [("channel", "1"), *expected[:2]]
    assert [(params["type"], params["maxResults"]) for params in searches] == expected
    assert ctx.ledger.usage()["search"] == 3


@pytest.mark.req("FR-2.5", "FR-2.6")
def test_subscriber_counts_do_not_affect_ranking_and_hidden_counts_are_omitted(settings_fixture, tmp_path):
    corpus = _corpus()
    unrelated = corpus["channels"][PASTA]
    unrelated["brandingSettings"]["channel"]["keywords"] += " linear algebra basis"
    baseline = find_similar_channels(
        _context(settings_fixture, transport=RecordingFixture(corpus)), "@la_channel1"
    )
    assert PASTA in [item.channel.id for item in baseline.items]

    unrelated["statistics"]["subscriberCount"] = "100000000"
    hidden_id = f"UCLA{2:020d}"
    hidden = corpus["channels"][hidden_id]
    hidden["statistics"].update(hiddenSubscriberCount=True, subscriberCount="12345")
    # A separate data dir, so the second run is not served the first run's cached responses (FR-7.8).
    fresh_settings = settings_fixture.model_copy(update={"data_dir": tmp_path / "changed"})
    changed = find_similar_channels(
        _context(fresh_settings, transport=RecordingFixture(corpus)), "@la_channel1"
    )
    assert [(item.channel.id, item.score) for item in changed.items] == [
        (item.channel.id, item.score) for item in baseline.items
    ]
    assert {item.channel.id for item in changed.items[:2]} == ALTERNATES
    by_id = {item.channel.id: item.channel for item in changed.items}
    assert by_id[PASTA].subscriber_count == 100_000_000
    assert by_id[hidden_id].hidden_subscriber_count and by_id[hidden_id].subscriber_count is None


@pytest.mark.req("FR-2.1", "FR-2.3")
@pytest.mark.parametrize(
    ("ref", "max_results"),
    [("@la_channel1", 0), ("@la_channel1", 26), ("@la_channel1", True), ("LA000000001", 10)],
)
def test_invalid_input_uses_no_quota(settings_fixture, ref, max_results):
    ctx = _context(settings_fixture)
    with pytest.raises(YviError) as raised:
        find_similar_channels(ctx, ref, max_results=max_results)
    assert raised.value.code == ErrorCode.INVALID_INPUT
    assert ctx.ledger.usage() == {"search": 0, "units": 0}


@pytest.mark.req("FR-2.1", "FR-2.3")
@pytest.mark.parametrize("ref", ["@doesnotexist", f"UCXX{999:020d}"])
def test_unknown_channel_returns_not_found_without_candidate_searches(settings_fixture, ref):
    ctx = _context(settings_fixture)
    with pytest.raises(YviError) as raised:
        find_similar_channels(ctx, ref)
    assert raised.value.code == ErrorCode.NOT_FOUND
    assert ctx.ledger.usage()["search"] == 0


def _add_algebra_channels(corpus):
    template = corpus["channels"][f"UCLA{2:020d}"]
    template_video = corpus["videos"]["LA000000002"]
    template_uploads = template["contentDetails"]["relatedPlaylists"]["uploads"]
    for number in range(1, 27):
        channel_id = f"UCZX{number:020d}"
        playlist_id = f"UU{channel_id[2:]}"
        video_id = f"ZX{number:09d}"
        channel = deepcopy(template)
        channel["id"] = channel_id
        channel["snippet"]["customUrl"] = f"@algebra_fixture{number}"
        channel["contentDetails"]["relatedPlaylists"]["uploads"] = playlist_id
        corpus["channels"][channel_id] = channel

        video = deepcopy(template_video)
        video["id"] = video_id
        video["snippet"]["channelId"] = channel_id
        corpus["videos"][video_id] = video
        corpus["playlists"][playlist_id] = {**corpus["playlists"][template_uploads], "id": playlist_id}
        corpus["playlist_items"][playlist_id] = [
            {"id": f"PIZX{number:06d}", "contentDetails": {"videoId": video_id}}
        ]


@pytest.mark.req("FR-2.2", "FR-2.3", "FR-2.4", "NFR-PERF-6")
def test_only_twenty_candidate_upload_profiles_are_enriched(settings_fixture):
    corpus = _corpus()
    _add_algebra_channels(corpus)
    transport = RecordingFixture(corpus)
    ctx = _context(settings_fixture, transport=transport)
    result = find_similar_channels(ctx, "@la_channel1", max_results=25)
    upload_requests = [call for call in transport.calls if call.api_method == "playlistItems.list"]
    assert len(upload_requests) == 21  # Seed plus twenty shortlisted channels.
    assert {call.params["maxResults"] for call in upload_requests} == {"25"}
    assert len(result.items) == 20 and result.warnings
    assert [(item.score, item.channel.id) for item in result.items] == sorted(
        [(item.score, item.channel.id) for item in result.items], key=lambda row: (-row[0], row[1])
    )
    assert ctx.ledger.usage()["search"] == 3
    assert ctx.ledger.usage()["units"] <= 60


@pytest.mark.req("FR-2.2", "FR-2.4", "FR-2.6")
def test_missing_or_unavailable_uploads_leave_metadata_only_profiles(settings_fixture):
    corpus = _corpus()
    corpus["channels"][SEED]["contentDetails"]["relatedPlaylists"]["uploads"] = "missing"
    alternative = f"UCLA{2:020d}"
    corpus["channels"][alternative]["contentDetails"]["relatedPlaylists"].clear()
    ctx = _context(settings_fixture, transport=RecordingFixture(corpus))
    result = find_similar_channels(ctx, "@la_channel1", max_results=2)
    assert result.items and all(item.reasons for item in result.items)
    assert {item.channel.id for item in result.items} == ALTERNATES
    assert all("similar category mix" not in item.reasons for item in result.items)


@pytest.mark.req("FR-2.2", "FR-2.3")
def test_upstream_error_from_uploads_is_returned(settings_fixture):
    transport = RecordingFixture(fail={"playlistItems.list": "backendError"})
    with pytest.raises(YviError) as caught:
        find_similar_channels(_context(settings_fixture, transport=transport), "@la_channel1")
    assert caught.value.code == ErrorCode.UPSTREAM_ERROR


@pytest.mark.req("FR-2.2", "FR-2.3")
def test_empty_metadata_and_no_uploads_returns_no_candidates_without_search(settings_fixture):
    corpus = _corpus()
    seed = corpus["channels"][SEED]
    seed["snippet"]["title"] = seed["snippet"]["description"] = ""
    seed["brandingSettings"]["channel"]["keywords"] = ""
    seed["contentDetails"]["relatedPlaylists"].clear()
    ctx = _context(settings_fixture, transport=RecordingFixture(corpus))
    result = find_similar_channels(ctx, SEED)
    assert result.seed.id == SEED and result.items == [] and result.warnings
    assert ctx.ledger.usage() == {"search": 0, "units": 1}


@pytest.mark.req("FR-2.2", "FR-2.4")
def test_profile_statistics_use_eligible_uploads_and_keep_public_channel_metadata(settings_fixture):
    ctx = _context(settings_fixture)
    (channel,) = ctx.provider.channels([SEED])
    profile = _profile(ctx, channel)
    assert profile.channel.country == "IN" and profile.channel.default_language == "en"
    assert profile.categories == {"27": 1.0}
    assert profile.median_duration_s == 451.5
    assert profile.uploads_per_30_days is not None and profile.uploads_per_30_days > 0

    (video,) = ctx.provider.videos(["LA000000001"])
    other = video.model_copy(update={"category_id": "10", "duration_s": 300})
    unknown = video.model_copy(update={"category_id": None, "duration_s": 0})
    assert category_distribution([video, other, unknown]) == {"27": 0.5, "10": 0.5}
    assert median_duration([video, other, unknown]) == 282.5
    assert median_duration([unknown]) is None and category_distribution([unknown]) == {}


EMPTY = "UCMEEMPTY000000000000000"  # the corpus channel whose statistics report 0 videos


def _uploads_requested(transport: RecordingFixture) -> set[str]:
    return {call.params["playlistId"] for call in transport.calls if call.api_method == "playlistItems.list"}


@pytest.mark.req("NFR-PERF-2", "FR-2.2")
def test_a_seed_reporting_no_videos_is_not_asked_for_uploads(settings_fixture):
    transport = RecordingFixture()
    result = find_similar_channels(_context(settings_fixture, transport=transport), EMPTY)
    assert f"UU{EMPTY[2:]}" not in _uploads_requested(transport)  # live, this is a 404 that is never cached
    assert any("No recent public uploads" in warning for warning in result.warnings)


@pytest.mark.req("NFR-PERF-2", "FR-2.2")
def test_candidates_reporting_no_videos_keep_a_metadata_profile_without_an_uploads_call(settings_fixture):
    corpus = _corpus()
    empty, other = sorted(ALTERNATES)
    corpus["channels"][empty]["statistics"]["videoCount"] = "0"
    transport = RecordingFixture(corpus)
    find_similar_channels(_context(settings_fixture, transport=transport), SEED)
    asked = _uploads_requested(transport)
    assert f"UU{empty[2:]}" not in asked
    assert (
        f"UU{other[2:]}" in asked
    )  # only a reported 0 skips the call; other candidates are profiled as before
