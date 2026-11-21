"""Lookup flows over the real transport chain in fixture mode (FR-8.1–FR-8.5, CON-7)."""

from datetime import UTC, datetime

import pytest

from yvi_mcp.errors import ErrorCode, YviError
from yvi_mcp.providers.base import FixedClock
from yvi_mcp.server.context import build_context
from yvi_mcp.services import lookup


@pytest.fixture
def fixture_ctx(settings_fixture):
    return build_context(settings_fixture, FixedClock(datetime(2026, 11, 20, 6, tzinfo=UTC)))


@pytest.mark.req("FR-8.1", "FR-8.3")
def test_resolve_video_url_spends_no_quota(fixture_ctx):
    result = lookup.resolve(fixture_ctx, "https://youtu.be/LA000000001?si=x")
    assert (result.kind, result.id, result.via) == ("video", "LA000000001", "url")
    assert all(used == 0 for used in fixture_ctx.ledger.usage().values())


@pytest.mark.req("FR-8.2")
def test_resolve_handle(fixture_ctx):
    result = lookup.resolve(fixture_ctx, "@la_channel1")
    assert (result.kind, result.id, result.via) == ("channel", "UCLA00000000000000000001", "handle")


@pytest.mark.req("FR-8.2")
def test_resolve_unknown_handle_is_not_found(fixture_ctx):
    with pytest.raises(YviError) as raised:
        lookup.resolve(fixture_ctx, "@no_such_channel")
    assert raised.value.code is ErrorCode.NOT_FOUND


@pytest.mark.req("FR-8.4", "FR-8.5")
def test_private_is_not_found_and_live_is_returned_with_warning(fixture_ctx):
    result = lookup.get_video_details(fixture_ctx, ["LA000000001", "PRIVATE0001", "LIVENOW0001", "bad ref!"])
    assert [v.id for v in result.videos] == ["LA000000001", "LIVENOW0001"]
    assert [(e.ref, e.code) for e in result.errors] == [
        ("bad ref!", "INVALID_INPUT"),
        ("PRIVATE0001", "NOT_FOUND"),
    ]
    assert any("LIVENOW0001 is live" in w for w in result.warnings)
    la = result.videos[0]
    assert (la.duration_hms, la.category_name) == ("4:25", "Education")


@pytest.mark.req("FR-8.4", "CON-7")
def test_chapters_from_corpus_description(fixture_ctx):
    view = lookup.get_video_details(fixture_ctx, ["GC000000002"]).videos[0]
    assert [c.start_s for c in view.chapters][:1] == [0]
    assert len(view.chapters) >= 3


@pytest.mark.req("FR-8.2", "FR-8.4")
def test_channel_details_with_recent_uploads(fixture_ctx):
    result = lookup.get_channel_details(fixture_ctx, "@la_channel1", recent_uploads=5)
    assert result.channel.id == "UCLA00000000000000000001"
    assert 1 <= len(result.recent_uploads) <= 5
    assert all(v.channel_id == "UCLA00000000000000000001" for v in result.recent_uploads)


@pytest.mark.req("FR-8.1", "FR-5.4")
def test_search_filters_by_duration_and_language(fixture_ctx):
    unfiltered = lookup.search_videos(fixture_ctx, "indian history", max_results=50)
    assert any(item.video.duration_s > 20 * 60 for item in unfiltered.items)

    result = lookup.search_videos(fixture_ctx, "indian history", max_duration_minutes=20, language="English")
    assert result.items
    for item in result.items:
        assert 0 < item.video.duration_s <= 20 * 60
        assert item.video.default_audio_language == "en"
    assert len(result.items) < len(unfiltered.items)
    assert result.warnings
    assert fixture_ctx.ledger.usage()["search"] == 2
