from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from yvi_mcp.models import (
    CHANNEL_ID_RE,
    VIDEO_ID_RE,
    Category,
    Channel,
    Chapter,
    Playlist,
    PlaylistItem,
    SearchHit,
    Subscription,
    Video,
    normalise_language,
)

PUBLISHED = datetime(2024, 5, 1, 12, 0, tzinfo=UTC)


def video(**overrides) -> Video:
    data = {
        "id": "LA000000001",
        "title": "Eigenvalues explained",
        "channel_id": "UCLA00000000000000000001",
        "channel_title": "LA Channel 1",
        "published_at": PUBLISHED,
        "duration_s": 600,
        "category_id": "27",
    }
    data.update(overrides)
    return Video(**data)


def channel(**overrides) -> Channel:
    data = {"id": "UCLA00000000000000000001", "title": "LA Channel 1"}
    data.update(overrides)
    return Channel(**data)


@pytest.mark.req("IR-10")
@pytest.mark.parametrize(
    "video_id", ["LA000000001", "dQw4w9WgXcQ", "PRIVATE0001", "SHORTS00001", "a_b-c_d-e_f"]
)
def test_valid_video_ids(video_id):
    assert video(id=video_id).id == video_id


@pytest.mark.req("IR-10")
@pytest.mark.parametrize("video_id", ["", "short", "LA0000000012", "LA00000000!", "LA 00000001"])
def test_invalid_video_ids_rejected(video_id):
    with pytest.raises(ValidationError):
        video(id=video_id)


@pytest.mark.req("IR-10")
@pytest.mark.parametrize("channel_id", ["UCLA00000000000000000001", "UC_x5XG1OV2P6uZZ5FSM9Ttw"])
def test_valid_channel_ids(channel_id):
    assert channel(id=channel_id).id == channel_id


@pytest.mark.req("IR-10")
@pytest.mark.parametrize(
    "channel_id",
    [
        "",
        "LA00000000000000000000001",
        "UCLA0000000000000000001",
        "UCLA000000000000000000001",
        "UULA00000000000000000001",
    ],
)
def test_invalid_channel_ids_rejected(channel_id):
    with pytest.raises(ValidationError):
        channel(id=channel_id)


@pytest.mark.req("IR-10")
def test_regexes_match_contract():
    assert VIDEO_ID_RE == r"^[A-Za-z0-9_-]{11}$"
    assert CHANNEL_ID_RE == r"^UC[A-Za-z0-9_-]{22}$"


@pytest.mark.req("IR-6")
def test_url_properties():
    assert video().url == "https://www.youtube.com/watch?v=LA000000001"
    assert channel().url == "https://www.youtube.com/channel/UCLA00000000000000000001"


@pytest.mark.req("FR-5.4")
@pytest.mark.parametrize(
    ("audio", "meta", "expected"),
    [
        ("en-US", None, "en"),
        (None, "hi-IN", "hi"),
        ("EN", "fr", "en"),  # audio language wins
        (None, None, None),
        ("", "", None),
        ("x", None, None),
        ("zh-Hans", None, "zh"),
    ],
)
def test_language_normalisation(audio, meta, expected):
    v = video(default_audio_language=audio, default_language=meta)
    assert v.language == expected


@pytest.mark.req("FR-5.4")
def test_normalise_language_helper():
    assert normalise_language(" en-GB ") == "en"
    assert normalise_language("12") is None


@pytest.mark.req("FR-5.3")
def test_duration_may_be_none_and_defaults():
    v = video(duration_s=None, category_id=None)
    assert v.duration_s is None
    assert v.tags == [] and v.topic_categories == []
    assert v.privacy_status == "public" and v.embeddable is True
    assert v.live_broadcast_content == "none"
    assert video().tags is not video().tags  # no shared mutable default


@pytest.mark.req("FR-2.5")
def test_channel_defaults():
    c = channel()
    assert c.hidden_subscriber_count is False
    assert c.subscriber_count is None
    assert c.keywords == []


@pytest.mark.req("IR-10")
def test_other_models_construct():
    assert Playlist(id="PL1", title="t", item_count=None, privacy_status="private").description == ""
    item = PlaylistItem(playlist_id="PL1", video_id="LA000000001", position=0, added_at=None)
    assert item.title == ""
    assert (
        Subscription(channel_id="UCLA00000000000000000001", title="x", subscribed_at=None).description == ""
    )
    assert Category(id="27", title="Education").title == "Education"
    assert Chapter(start_s=0, title="Intro").start_s == 0
    hit = SearchHit(kind="video", id="LA000000001", title="t", channel_id="UCLA00000000000000000001", rank=1)
    assert hit.kind == "video"
    with pytest.raises(ValidationError):
        SearchHit(kind="playlist", id="x", title="t", channel_id="c", rank=1)
