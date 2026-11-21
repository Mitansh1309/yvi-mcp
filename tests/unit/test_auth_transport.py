import pytest

from yvi_mcp.auth.manager import FixtureTokenManager, TokenManager
from yvi_mcp.config import Settings
from yvi_mcp.errors import ErrorCode, YviError
from yvi_mcp.providers.base import ApiCall
from yvi_mcp.server.context import build_context
from yvi_mcp.transports.auth import AuthCheckingTransport
from yvi_mcp.transports.live import LiveTransport

PUBLIC = ApiCall("videos.list", "GET", "/videos", {"id": "LA000000001"})
MINE = ApiCall("playlists.list", "GET", "/playlists", {"mine": "true"}, user_scoped=True)
INSERT = ApiCall("playlists.insert", "POST", "/playlists", {}, body={}, user_scoped=True)


class Inner:
    def __init__(self):
        self.calls = []

    def send(self, call):
        self.calls.append(call)
        return {"items": []}


def fixture_settings(tmp_path, state, **kw):
    return Settings(_env_file=None, mode="fixture", data_dir=tmp_path, fixture_auth=state, **kw)


@pytest.mark.req("FR-6.3", "FR-6.2")
@pytest.mark.parametrize(
    ("state", "mine", "insert"),
    [
        ("ok", None, None),
        ("readonly", None, ErrorCode.INSUFFICIENT_SCOPE),
        ("none", ErrorCode.AUTH_REQUIRED, ErrorCode.AUTH_REQUIRED),
        ("expired", ErrorCode.AUTH_REQUIRED, ErrorCode.AUTH_REQUIRED),
    ],
)
def test_each_fixture_auth_state(tmp_path, state, mine, insert):
    inner = Inner()
    transport = AuthCheckingTransport(inner, FixtureTokenManager(fixture_settings(tmp_path, state)))
    assert transport.send(PUBLIC) == {"items": []}  # public reads never need sign-in
    for call, expected in ((MINE, mine), (INSERT, insert)):
        if expected is None:
            transport.send(call)
        else:
            with pytest.raises(YviError) as info:
                transport.send(call)
            assert info.value.code is expected
    assert inner.calls[0] is PUBLIC
    refused = sum(1 for expected in (mine, insert) if expected is not None)
    assert len(inner.calls) == 3 - refused  # refused calls never reach the inner transport


@pytest.mark.req("FR-6.3")
def test_expired_sign_in_still_allows_public_reads_end_to_end(tmp_path):
    """FR-6.3: after the 7-day expiry, personal data fails with AUTH_REQUIRED but public data still works."""
    ctx = build_context(fixture_settings(tmp_path, "expired"))
    assert ctx.provider.videos(["LA000000001"])[0].id == "LA000000001"
    with pytest.raises(YviError) as info:
        ctx.provider.my_playlists(5)
    assert info.value.code is ErrorCode.AUTH_REQUIRED and "7 days" in info.value.message
    assert ctx.ledger.usage()["units"] == 1  # the refused call reached nothing and cost nothing


@pytest.mark.req("CON-8")
def test_context_picks_token_manager_by_mode(tmp_path):
    fixture_ctx = build_context(fixture_settings(tmp_path, "ok"))
    assert isinstance(fixture_ctx.token_manager, FixtureTokenManager)
    live_ctx = build_context(Settings(_env_file=None, mode="live", data_dir=tmp_path))
    assert isinstance(live_ctx.token_manager, TokenManager)
    base = live_ctx.provider.transport.inner.inner
    assert isinstance(base, LiveTransport) and base.credentials is live_ctx.token_manager
