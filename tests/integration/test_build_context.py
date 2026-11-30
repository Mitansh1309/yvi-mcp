import copy
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

import yvi_mcp.transports.fixture as fixture_module
from yvi_mcp.config import Settings, load_weights
from yvi_mcp.errors import ErrorCode, YviError
from yvi_mcp.providers.base import FixedClock
from yvi_mcp.server.context import AppContext, build_context
from yvi_mcp.transports.caching import CachingTransport
from yvi_mcp.transports.live import LiveTransport
from yvi_mcp.transports.quota import QuotaTrackingTransport

VIDEOS = json.loads(
    (Path(__file__).resolve().parents[1] / "data" / "api" / "videos_list.json").read_text("utf-8")
)
CATEGORIES = {"items": [{"id": "27", "snippet": {"title": "Education"}}]}
HAS_FIXTURE = hasattr(fixture_module, "FixtureTransport")


class StubTransport:
    def __init__(self, fail_categories=False):
        self.calls = []
        self.fail_categories = fail_categories

    def send(self, call):
        self.calls.append(call)
        if call.api_method == "videoCategories.list":
            if self.fail_categories:
                raise YviError(ErrorCode.UPSTREAM_ERROR, "down", hint="retry")
            return copy.deepcopy(CATEGORIES)
        return copy.deepcopy(VIDEOS)


def settings(tmp_path, **kw):
    return Settings(_env_file=None, data_dir=tmp_path, **{"mode": "live", "api_key": "TEST-key", **kw})


@pytest.mark.req("CON-8", "FR-7.1")
def test_chain_records_one_unit_per_request(tmp_path):
    ctx = build_context(
        settings(tmp_path), FixedClock(datetime(2026, 11, 20, 12, tzinfo=UTC)), base_transport=StubTransport()
    )
    assert isinstance(ctx, AppContext)
    videos = ctx.provider.videos(["LA000000001"])
    assert videos[0].title == "Eigenvalues and eigenvectors, visually"
    assert ctx.ledger.usage() == {"units": 1, "search": 0}
    assert ctx.weights == load_weights()


@pytest.mark.req("CON-8")
def test_chain_order_and_live_base(tmp_path):
    ctx = build_context(settings(tmp_path))
    chain = ctx.provider.transport
    assert isinstance(chain, CachingTransport)
    assert chain.store is ctx.cache
    assert isinstance(chain.inner, QuotaTrackingTransport)
    assert isinstance(chain.inner.inner, LiveTransport)


@pytest.mark.req("FR-4.2")
def test_category_names_load_once(tmp_path):
    stub = StubTransport()
    ctx = build_context(settings(tmp_path), base_transport=stub)
    assert ctx.category_name("27") == "Education"
    assert ctx.category_name("99") is None and ctx.category_name(None) is None
    assert [c.api_method for c in stub.calls] == ["videoCategories.list"]  # one call per process


@pytest.mark.req("NFR-QUAL-3")
def test_category_failure_is_not_cached(tmp_path):
    stub = StubTransport(fail_categories=True)
    ctx = build_context(settings(tmp_path), base_transport=stub)
    assert ctx.category_name("27") is None
    stub.fail_categories = False
    assert ctx.category_name("27") == "Education"


@pytest.mark.skipif(not HAS_FIXTURE, reason="FixtureTransport (SS, Day 3) not merged yet")
@pytest.mark.req("CON-8", "IR-10")
def test_fixture_mode_builds_and_charges(tmp_path):
    ctx = build_context(settings(tmp_path, mode="fixture"))
    (video,) = ctx.provider.videos(["LA000000001"])
    assert video.id == "LA000000001"
    assert ctx.ledger.usage()["units"] == 1
