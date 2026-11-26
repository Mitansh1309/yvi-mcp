"""Shared pytest configuration and fixtures (docs/contracts.md B11).

More fixtures (fixed_clock, fake_provider, fixture_ctx, ledger_spy) are added by their owners as the
modules they need land.
"""

# Owner: MS, Day 1 (mcp_client and settings_fixture added Day 2)

import contextlib
import os

import pytest
from mcp.shared.memory import create_connected_server_and_client_session

from yvi_mcp.config import Settings
from yvi_mcp.server.app import create_app


def pytest_configure(config):
    # Also declared in pyproject.toml; registering here keeps `--strict-markers` safe if run standalone.
    config.addinivalue_line("markers", "req(*ids): SRS requirement IDs verified by this test")
    config.addinivalue_line("markers", "live: calls the real YouTube API; excluded by default")


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def settings_fixture(tmp_path, monkeypatch) -> Settings:
    """Fixture mode, temp data dir, writes allowed; isolated from the developer's YVI_* env and .env."""
    for name in list(os.environ):
        if name.startswith("YVI_"):
            monkeypatch.delenv(name)
    return Settings(_env_file=None, mode="fixture", data_dir=tmp_path, read_only=False)


@pytest.fixture
def mcp_app(settings_fixture):
    """A fresh server in fixture mode; ``mcp_app.yvi_context`` is its AppContext."""
    return create_app(settings_fixture)


@pytest.fixture
async def mcp_client(mcp_app):
    """An in-memory MCP client session connected to a fresh server (TQ-3)."""
    async with create_connected_server_and_client_session(mcp_app._mcp_server) as client:
        yield client


@contextlib.asynccontextmanager
async def _client_for(settings: Settings):
    app = create_app(settings)
    async with create_connected_server_and_client_session(app._mcp_server) as client:
        yield client, app.yvi_context


@pytest.fixture
def client_for():
    """``async with client_for(settings) as (client, ctx)``: a server built with custom settings."""
    return _client_for
