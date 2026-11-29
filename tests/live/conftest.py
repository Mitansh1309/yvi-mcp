"""Live tests: real YouTube API on a small fixed budget (TQ-5, NFR-BR-2, Appendix D4).

Every test here is marked ``live`` and is skipped unless ``YVI_API_KEY`` is set. ``pytest`` leaves them out by
default (``-m 'not live'``); run them with ``uv run pytest -m live``. All tests in a run share one AppContext,
so its ledger and guard hold the whole run to 5 searches and 500 units. Live tests never write (read-only).
"""

# Owner: PK, Day 7

import contextlib
import os

import pytest
from mcp.shared.memory import create_connected_server_and_client_session

from yvi_mcp.config import Settings
from yvi_mcp.server.app import create_app
from yvi_mcp.server.context import AppContext, build_context

LIVE_BUDGET_SEARCH = 5
LIVE_BUDGET_UNITS = 500


def pytest_collection_modifyitems(config, items):
    if os.environ.get("YVI_API_KEY"):
        return
    skip = pytest.mark.skip(reason="YVI_API_KEY is not set")
    for item in items:
        if item.get_closest_marker("live") is not None:  # not item.keywords: it holds the dir name
            item.add_marker(skip)


@pytest.fixture(scope="session")
def live_settings(tmp_path_factory) -> Settings:
    """Live mode, the run's budget, a temporary data dir, read-only; the key comes from the environment."""
    return Settings(
        _env_file=None,
        mode="live",
        api_key=os.environ.get("YVI_API_KEY"),
        data_dir=tmp_path_factory.mktemp("live-data"),
        budget_search=LIVE_BUDGET_SEARCH,
        budget_units=LIVE_BUDGET_UNITS,
        read_only=True,
        live_video_id=os.environ.get("YVI_LIVE_VIDEO_ID") or Settings.model_fields["live_video_id"].default,
    )


@pytest.fixture(scope="session")
def live_ctx(live_settings) -> AppContext:
    return build_context(live_settings)


@pytest.fixture
def live_client(live_settings, live_ctx):
    """``async with live_client() as client``: an in-memory MCP client on the shared live context."""

    @contextlib.asynccontextmanager
    async def connect():
        app = create_app(live_settings, live_ctx)
        async with create_connected_server_and_client_session(app._mcp_server) as client:
            yield client

    return connect


@pytest.fixture
def anyio_backend():
    return "asyncio"
