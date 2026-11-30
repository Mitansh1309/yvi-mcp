"""Sign-out leaves no personal data behind (NFR-SEC-6, FR-6.5).

The real ``yvi-mcp auth logout`` command runs against a real encrypted token file and the server's cache,
after user-scoped calls have cached the user's likes, subscriptions and playlists. Only the HTTP client is
replaced, so the revoke request is answered offline.
"""

# Owner: PK, Day 8

import sqlite3

import httpx
import pytest
from pydantic import AnyUrl
from typer.testing import CliRunner

from yvi_mcp.auth import cli as auth_cli
from yvi_mcp.auth.manager import REVOKE_URL, TokenManager
from yvi_mcp.auth.token_store import FileTokenStore
from yvi_mcp.config import Settings

pytestmark = pytest.mark.anyio

TOKEN = {
    "token": "TEST-access",
    "refresh_token": "TEST-refresh",
    "client_id": "TEST-client",
    "scopes": ["https://www.googleapis.com/auth/youtube.readonly"],
}


def _rows(settings: Settings) -> dict[int, int]:
    """Cache rows by ``user_scoped`` (0 public, 1 personal), read straight from the database file."""
    [db] = list(settings.data_dir.glob("*.db")) or list(settings.data_dir.glob("*.sqlite*"))
    with sqlite3.connect(db) as conn:
        rows = dict(conn.execute("SELECT user_scoped, COUNT(*) FROM cache GROUP BY user_scoped").fetchall())
    return {0: rows.get(0, 0), 1: rows.get(1, 0)}


async def _fill_cache(client_for, settings: Settings) -> None:
    async with client_for(settings) as (client, ctx):
        for name, args in [
            ("get_video_details", {"refs": ["LA000000001"]}),  # public
            ("recommend_videos", {"max_results": 3}),  # personal
            ("analyse_engagement", {}),  # personal
        ]:
            assert (await client.call_tool(name, args)).isError is False, name
        for uri in ("youtube://me/liked", "youtube://me/playlists", "youtube://me/subscriptions"):
            await client.read_resource(AnyUrl(uri))
        ctx.ledger.conn.close()


@pytest.mark.req("NFR-SEC-6", "FR-6.5")
async def test_logout_purges_personal_cache_and_deletes_the_token(
    tmp_path, isolated_env, monkeypatch, client_for
):
    data_dir = tmp_path / "data"
    settings = Settings(_env_file=None, mode="fixture", data_dir=data_dir)
    await _fill_cache(client_for, settings)
    before = _rows(settings)
    assert before[1] > 0 and before[0] > 0

    store = FileTokenStore(data_dir)
    store.save(TOKEN)
    assert store.token_path.exists() and store.key_path.exists()

    revoked = []

    def google(request: httpx.Request) -> httpx.Response:
        revoked.append(request)
        return httpx.Response(200)

    http = httpx.Client(transport=httpx.MockTransport(google))
    monkeypatch.setattr(auth_cli, "get_manager", lambda s: TokenManager(s, store=store, http=http))
    monkeypatch.chdir(tmp_path)  # no .env from the repository
    monkeypatch.setenv("YVI_DATA_DIR", str(data_dir))
    monkeypatch.setenv("YVI_MODE", "live")

    result = CliRunner().invoke(auth_cli.app, ["logout"])
    assert result.exit_code == 0, result.output
    assert f"{before[1]} cached personal items purged" in result.output
    assert "revoked with Google" in result.output

    after = _rows(settings)
    assert after[1] == 0  # no personal rows left
    assert after[0] == before[0]  # public data may stay cached
    assert not store.token_path.exists() and not store.key_path.exists()
    assert store.load() is None
    [request] = revoked
    assert str(request.url) == REVOKE_URL and request.method == "POST"
    assert b"TEST-refresh" in request.content  # the refresh token is revoked, so every access token dies too
    assert "TEST-refresh" not in result.output and "TEST-access" not in result.output


@pytest.mark.req("NFR-SEC-6", "FR-6.5")
def test_logout_still_deletes_locally_when_google_is_unreachable(tmp_path, isolated_env):
    settings = Settings(_env_file=None, mode="live", data_dir=tmp_path)
    store = FileTokenStore(tmp_path)
    store.save(TOKEN)

    def offline(request):
        raise httpx.ConnectError("offline", request=request)

    manager = TokenManager(settings, store=store, http=httpx.Client(transport=httpx.MockTransport(offline)))
    result = manager.logout(purge=lambda: 0)
    assert result == {"had_token": True, "revoked": False, "purged": 0}
    assert store.load() is None and not store.token_path.exists()
