import json
from copy import deepcopy
from importlib.resources import files

import pytest

from yvi_mcp.config import Settings
from yvi_mcp.errors import ErrorCode, YviError
from yvi_mcp.providers.api_provider import MAX_PAGES
from yvi_mcp.server.context import build_context
from yvi_mcp.services import me
from yvi_mcp.transports.fixture import FixtureTransport

BIG_PLAYLIST = "PLBIG0000001"


def _big_corpus() -> dict:
    """The packaged corpus with a heavy user: every public video liked, 250 subscriptions, 25 playlists and
    one playlist of 230 items, so every FR-3.1 cap and the page guard are exercised."""
    corpus = json.loads(files("yvi_mcp").joinpath("data", "corpus.json").read_text(encoding="utf-8"))
    profile = corpus["me"]["default"]
    videos = corpus["videos"].items()
    public = [vid for vid, v in videos if v.get("status", {}).get("privacyStatus") != "private"]
    profile["liked_video_ids"] = public
    template = profile["subscriptions"][0]
    subs = []
    for i in range(250):
        sub = deepcopy(template)
        sub["id"] = f"SUBBIG{i:06d}"
        sub["snippet"]["title"] = f"Channel {i}"
        subs.append(sub)
    profile["subscriptions"] = subs
    first_playlist = corpus["playlists"][profile["playlist_ids"][0]]
    ids = []
    for i in range(25):
        pid = f"PLBIGLIST{i:03d}"
        playlist = deepcopy(first_playlist)
        playlist["id"] = pid
        corpus["playlists"][pid] = playlist
        corpus["playlist_items"][pid] = []
        ids.append(pid)
    profile["playlist_ids"] = ids
    corpus["playlists"][BIG_PLAYLIST] = deepcopy(first_playlist) | {"id": BIG_PLAYLIST}
    item = corpus["playlist_items"]["PLSYNTH000001"][0]
    corpus["playlist_items"][BIG_PLAYLIST] = [
        deepcopy(item) | {"id": f"{BIG_PLAYLIST}_{i:03d}"} for i in range(230)
    ]
    return corpus


class Recording(FixtureTransport):
    def __init__(self, corpus=None, profile="default"):
        super().__init__(corpus=corpus, profile=profile)
        self.calls = []

    def send(self, call):
        self.calls.append(call)
        return super().send(call)


def _ctx(tmp_path, transport, **settings):
    s = Settings(_env_file=None, mode="fixture", data_dir=tmp_path, **settings)
    return build_context(s, base_transport=transport)


@pytest.fixture(scope="module")
def corpus():
    return _big_corpus()


@pytest.mark.req("FR-3.1")
@pytest.mark.parametrize(("asked", "got"), [(7, 7), (50, 50), (200, 200), (1000, 200)])
def test_liked_caps(tmp_path, corpus, asked, got):
    transport = Recording(corpus)
    liked = me.my_liked(_ctx(tmp_path, transport), asked)
    assert len(liked) == got
    assert len({v.id for v in liked}) == got and liked[0].url.startswith("https://www.youtube.com/watch?v=")
    pages = [c for c in transport.calls if c.params.get("myRating") == "like"]
    assert len(pages) == -(-got // 50) <= MAX_PAGES  # never more pages than needed, never more than 4


@pytest.mark.req("FR-3.1")
@pytest.mark.parametrize(("asked", "got"), [(7, 7), (50, 50), (200, 200), (250, 200)])
def test_subscription_caps(tmp_path, corpus, asked, got):
    subs = me.my_subscriptions(_ctx(tmp_path, Recording(corpus)), asked)
    assert len(subs) == got
    assert subs[0].url == f"https://www.youtube.com/channel/{subs[0].channel_id}"


@pytest.mark.req("FR-3.1")
@pytest.mark.parametrize(("asked", "got"), [(7, 7), (20, 20), (50, 20)])
def test_playlist_caps(tmp_path, corpus, asked, got):
    playlists = me.my_playlists(_ctx(tmp_path, Recording(corpus)), asked)
    assert len(playlists) == got
    assert playlists[0].url == f"https://www.youtube.com/playlist?list={playlists[0].id}"


@pytest.mark.req("FR-3.1")
@pytest.mark.parametrize(("asked", "got"), [(7, 7), (50, 50), (200, 200), (230, 200)])
def test_playlist_items_respect_caps_and_max_pages(tmp_path, corpus, asked, got):
    transport = Recording(corpus)
    items = _ctx(tmp_path, transport).provider.playlist_items(BIG_PLAYLIST, asked)
    assert len(items) == got
    assert sum(c.api_method == "playlistItems.list" for c in transport.calls) <= MAX_PAGES


@pytest.mark.req("FR-3.1")
def test_empty_profile_gives_empty_lists(tmp_path):
    ctx = _ctx(tmp_path, Recording(profile="empty"), fixture_user="empty")
    assert me.my_liked(ctx) == [] and me.my_subscriptions(ctx) == [] and me.my_playlists(ctx) == []


@pytest.mark.req("FR-3.1")
def test_default_profile_reads_everything_under_the_cap(tmp_path):
    ctx = _ctx(tmp_path, Recording())
    assert (len(me.my_liked(ctx)), len(me.my_subscriptions(ctx)), len(me.my_playlists(ctx))) == (40, 8, 3)


@pytest.mark.req("FR-6.3")
@pytest.mark.parametrize("state", ["none", "expired"])
def test_signed_out_user_gets_auth_required_before_any_request(tmp_path, state):
    transport = Recording()
    ctx = _ctx(tmp_path, transport, fixture_auth=state)
    for read in (me.my_liked, me.my_subscriptions, me.my_playlists):
        with pytest.raises(YviError) as raised:
            read(ctx)
        assert raised.value.code is ErrorCode.AUTH_REQUIRED
    assert transport.calls == []


@pytest.mark.req("FR-3.1")
def test_negative_count_is_invalid(tmp_path):
    with pytest.raises(YviError) as raised:
        me.my_liked(_ctx(tmp_path, Recording()), -1)
    assert raised.value.code is ErrorCode.INVALID_INPUT


@pytest.mark.req("FR-3.1", "NFR-SEC-6")
def test_own_playlists_items_are_read_signed_in_and_others_publicly(tmp_path):
    transport = Recording()
    ctx = _ctx(tmp_path, transport)
    own = me.my_playlists(ctx)[0].id  # a private playlist of the fixture user
    assert ctx.provider.playlist_items(own, 50)
    ctx.provider.playlist_items("UULA00000000000000000001", 10)  # a channel's public uploads
    reads = {c.params["playlistId"]: c for c in transport.calls if c.api_method == "playlistItems.list"}
    assert reads[own].user_scoped is True  # an API-key request would be refused for a private playlist
    assert reads["UULA00000000000000000001"].user_scoped is False
    # Cached as personal data, so it lives 15 minutes and auth logout purges it.
    assert ctx.cache.purge_user_data() >= 2  # the playlists list and this playlist's items
