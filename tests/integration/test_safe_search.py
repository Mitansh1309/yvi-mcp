import contextlib

import pytest

from yvi_mcp.config import Settings
from yvi_mcp.errors import YviError
from yvi_mcp.server.context import build_context
from yvi_mcp.services import lookup
from yvi_mcp.services.similar_videos import find_similar_videos
from yvi_mcp.transports.fixture import FixtureTransport


class Recording(FixtureTransport):
    def __init__(self):
        super().__init__()
        self.calls = []

    def send(self, call):
        self.calls.append(call)
        return super().send(call)


def _searches(settings):
    transport = Recording()
    ctx = build_context(settings, base_transport=transport)
    lookup.search_videos(ctx, "linear algebra", max_results=5)
    find_similar_videos(ctx, "LA000000001", max_results=3)
    with contextlib.suppress(YviError):  # a /c/ name costs one channel search even when nothing matches
        lookup.resolve(ctx, "https://www.youtube.com/c/NoSuchCustomName")
    return [c for c in transport.calls if c.api_method == "search.list"]


@pytest.mark.req("NFR-SAFE-4")
def test_every_search_uses_moderate_by_default(tmp_path, monkeypatch):
    monkeypatch.delenv("YVI_SAFE_SEARCH", raising=False)
    searches = _searches(Settings(_env_file=None, mode="fixture", data_dir=tmp_path))
    assert len(searches) >= 3  # keyword search, similar-video candidates, /c/ custom URL
    assert {c.params["safeSearch"] for c in searches} == {"moderate"}


@pytest.mark.req("NFR-SAFE-4")
def test_yvi_safe_search_strict_changes_every_search(tmp_path, monkeypatch):
    monkeypatch.setenv("YVI_SAFE_SEARCH", "strict")
    searches = _searches(Settings(_env_file=None, mode="fixture", data_dir=tmp_path))
    assert searches and {c.params["safeSearch"] for c in searches} == {"strict"}
