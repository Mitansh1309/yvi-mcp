import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest
import respx
from google.auth.exceptions import RefreshError, TransportError
from google.oauth2.credentials import Credentials

from yvi_mcp.auth.manager import FIXTURE_TOKEN, REVOKE_URL, FixtureTokenManager, TokenManager
from yvi_mcp.auth.oauth import SCOPE_READ, SCOPE_WRITE
from yvi_mcp.config import Settings
from yvi_mcp.errors import ErrorCode, YviError

CLIENT_ID = "TEST-client.apps.googleusercontent.com"


class MemoryStore:
    backend = "keyring"

    def __init__(self, data=None):
        self.data = data

    def load(self):
        return json.loads(json.dumps(self.data)) if self.data else None

    def save(self, data):
        self.data = data

    def delete(self):
        self.data = None


class FakeCreds:
    def __init__(self, scopes, token="TEST-access-1"):  # noqa: S107 - fake value
        self.scopes = scopes
        self.token = token

    def to_json(self):
        return json.dumps(
            {
                "token": self.token,
                "refresh_token": "TEST-refresh-1",
                "token_uri": "https://oauth2.googleapis.com/token",
                "client_id": CLIENT_ID,
                "client_secret": "TEST-secret",
                "scopes": self.scopes,
                "expiry": "2030-01-01T00:00:00Z",
            }
        )


class Consent:
    def __init__(self, granted=None, error=None):
        self.granted = granted
        self.error = error
        self.calls = []

    def __call__(self, client_secrets, scopes, timeout_s, show_url=False):
        self.calls.append({"scopes": scopes, "timeout_s": timeout_s, "show_url": show_url})
        if self.error:
            raise self.error
        return FakeCreds(self.granted or scopes)


@pytest.fixture
def secrets(tmp_path):
    path = tmp_path / "client_secret.json"
    path.write_text(json.dumps({"installed": {"client_id": CLIENT_ID, "client_secret": "TEST-secret"}}))
    return path


def manager(tmp_path, secrets, data=None, consent=None):
    settings = Settings(_env_file=None, mode="live", data_dir=tmp_path, client_secrets=secrets)
    store = MemoryStore(data)
    return TokenManager(settings, store, consent=consent or Consent()), store


def stored(scopes=(SCOPE_READ,), expiry="2030-01-01T00:00:00Z", **extra):
    return {
        "token": "TEST-access-old",
        "refresh_token": "TEST-refresh-1",
        "token_uri": "https://oauth2.googleapis.com/token",
        "client_id": CLIENT_ID,
        "scopes": list(scopes),
        "expiry": expiry,
        **extra,
    }


@pytest.mark.req("FR-6.1", "IR-14")
def test_login_requests_read_scope_only_and_saves(tmp_path, secrets):
    consent = Consent()
    m, store = manager(tmp_path, secrets, consent=consent)
    status = m.login()
    assert consent.calls[0]["scopes"] == [SCOPE_READ] and consent.calls[0]["show_url"] is True
    assert status.authorised and status.scopes == [SCOPE_READ] and status.storage == "keyring"
    assert "client_secret" not in store.data  # not duplicated into the token store
    m.set_has_channel(True)
    assert m.status().has_channel is True
    m.login()  # signing in again keeps the channel flag
    assert m.status().has_channel is True


@pytest.mark.req("FR-6.2", "IR-14")
def test_login_write_requests_both_scopes(tmp_path, secrets):
    consent = Consent()
    m, _ = manager(tmp_path, secrets, consent=consent)
    m.login(write=True)
    assert consent.calls[0]["scopes"] == [SCOPE_READ, SCOPE_WRITE]


@pytest.mark.req("FR-6.3")
def test_valid_token_returned_without_refresh(tmp_path, secrets, monkeypatch):
    monkeypatch.setattr(Credentials, "refresh", lambda self, req: pytest.fail("no refresh expected"))
    m, _ = manager(tmp_path, secrets, stored())
    assert m.access_token("read") == "TEST-access-old"


@pytest.mark.req("FR-6.3")
def test_expired_token_refreshes_and_saves(tmp_path, secrets, monkeypatch):
    def refresh(self, request):
        self.token = "TEST-access-new"  # noqa: S105 - fake value
        self.expiry = datetime.now(UTC).replace(tzinfo=None) + timedelta(hours=1)

    monkeypatch.setattr(Credentials, "refresh", refresh)
    m, store = manager(tmp_path, secrets, stored(expiry="2020-01-01T00:00:00Z", has_channel=True))
    assert m.access_token() == "TEST-access-new"
    assert store.data["token"] == "TEST-access-new"  # noqa: S105 - fake value
    assert store.data["has_channel"] is True


@pytest.mark.req("FR-6.3", "CON-5")
def test_invalid_grant_gives_auth_required_with_7_day_hint(tmp_path, secrets, monkeypatch):
    def refresh(self, request):
        raise RefreshError("invalid_grant: Token has been expired or revoked.")

    monkeypatch.setattr(Credentials, "refresh", refresh)
    m, _ = manager(tmp_path, secrets, stored(expiry="2020-01-01T00:00:00Z"))
    with pytest.raises(YviError) as info:
        m.access_token()
    assert info.value.code is ErrorCode.AUTH_REQUIRED
    assert "7 days" in info.value.message and "auth login" in info.value.hint


@pytest.mark.req("FR-6.3", "IR-18")
def test_refresh_network_failure(tmp_path, secrets, monkeypatch):
    def refresh(self, request):
        raise TransportError("offline")

    monkeypatch.setattr(Credentials, "refresh", refresh)
    m, _ = manager(tmp_path, secrets, stored(expiry="2020-01-01T00:00:00Z"))
    with pytest.raises(YviError) as info:
        m.access_token()
    assert info.value.code is ErrorCode.UPSTREAM_ERROR


@pytest.mark.req("FR-6.3")
def test_no_refresh_token_is_expired(tmp_path, secrets):
    data = stored(expiry="2020-01-01T00:00:00Z")
    del data["refresh_token"]
    m, _ = manager(tmp_path, secrets, data)
    with pytest.raises(YviError) as info:
        m.access_token()
    assert info.value.code is ErrorCode.AUTH_REQUIRED


@pytest.mark.req("FR-6.3")
def test_not_signed_in(tmp_path, secrets):
    m, _ = manager(tmp_path, secrets)
    with pytest.raises(YviError) as info:
        m.access_token()
    assert info.value.code is ErrorCode.AUTH_REQUIRED and "auth login" in info.value.hint


@pytest.mark.req("FR-6.2", "IR-14")
def test_write_without_write_scope_is_insufficient(tmp_path, secrets):
    m, _ = manager(tmp_path, secrets, stored())
    with pytest.raises(YviError) as info:
        m.access_token("write")
    assert info.value.code is ErrorCode.INSUFFICIENT_SCOPE and "--write" in info.value.hint
    m2, _ = manager(tmp_path, secrets, stored(scopes=[SCOPE_WRITE]))
    assert m2.access_token("read") == "TEST-access-old"  # youtube scope also covers reads
    assert m2.access_token("write") == "TEST-access-old"


@pytest.mark.req("FR-6.2")
def test_ensure_write_scope(tmp_path, secrets):
    already = Consent()
    m, _ = manager(tmp_path, secrets, stored(scopes=[SCOPE_READ, SCOPE_WRITE]), already)
    m.ensure_write_scope()
    assert already.calls == []

    consent = Consent()
    m, store = manager(tmp_path, secrets, stored(), consent)
    m.ensure_write_scope()
    assert consent.calls[0]["scopes"] == [SCOPE_READ, SCOPE_WRITE] and consent.calls[0]["show_url"] is False
    assert SCOPE_WRITE in store.data["scopes"]


@pytest.mark.req("FR-6.2")
@pytest.mark.parametrize(
    "consent",
    [Consent(error=YviError(ErrorCode.AUTH_REQUIRED, "timeout", hint="x")), Consent(granted=[SCOPE_READ])],
    ids=["timeout-or-denied", "write-not-granted"],
)
def test_ensure_write_scope_failures(tmp_path, secrets, consent):
    m, _ = manager(tmp_path, secrets, stored(), consent)
    with pytest.raises(YviError) as info:
        m.ensure_write_scope()
    assert info.value.code is ErrorCode.INSUFFICIENT_SCOPE and "auth login --write" in info.value.hint


@pytest.mark.req("FR-6.4", "NFR-SEC-1")
def test_status_never_contains_token_values(tmp_path, secrets):
    m, _ = manager(tmp_path, secrets, stored(has_channel=False))
    status = m.status()
    dumped = status.model_dump_json()
    assert "TEST-access" not in dumped and "TEST-refresh" not in dumped and "ya29" not in dumped
    assert status.authorised and status.has_channel is False
    assert status.token_expiry == datetime(2030, 1, 1, tzinfo=UTC)
    signed_out, _ = manager(tmp_path, secrets)
    assert signed_out.status().authorised is False and signed_out.status().storage == "none"


@respx.mock
@pytest.mark.req("FR-6.5", "NFR-SEC-6")
def test_logout_revokes_deletes_and_purges(tmp_path, secrets):
    route = respx.post(REVOKE_URL).mock(return_value=httpx.Response(200))
    m, store = manager(tmp_path, secrets, stored())
    purged = []
    result = m.logout(purge=lambda: purged.append(1) or 7)
    assert result == {"had_token": True, "revoked": True, "purged": 7}
    assert store.data is None and purged == [1]
    body = route.calls.last.request.content.decode()
    assert body == "token=TEST-refresh-1"  # sent in the body, not the URL
    assert "token" not in route.calls.last.request.url.params


@respx.mock
@pytest.mark.req("FR-6.5")
def test_logout_still_deletes_when_revoke_fails(tmp_path, secrets):
    respx.post(REVOKE_URL).mock(side_effect=httpx.ConnectError("offline"))
    m, store = manager(tmp_path, secrets, stored())
    assert m.logout() == {"had_token": True, "revoked": False, "purged": 0}
    assert store.data is None


@pytest.mark.req("FR-6.5")
def test_logout_when_signed_out(tmp_path, secrets):
    m, _ = manager(tmp_path, secrets)
    assert m.logout(purge=lambda: 0) == {"had_token": False, "revoked": False, "purged": 0}


@pytest.mark.req("IR-13")
def test_wrong_client_or_missing_secrets_file(tmp_path, secrets):
    old = stored(expiry="2020-01-01T00:00:00Z", client_id="TEST-other-client")
    m, _ = manager(tmp_path, secrets, old)
    with pytest.raises(YviError) as info:
        m.access_token()
    assert "different OAuth client" in info.value.message

    m2, _ = manager(tmp_path, tmp_path / "missing.json", stored(expiry="2020-01-01T00:00:00Z"))
    with pytest.raises(YviError) as info:
        m2.access_token()
    assert info.value.code is ErrorCode.AUTH_REQUIRED and "YVI_CLIENT_SECRETS" in info.value.hint


@pytest.mark.req("FR-6.3", "FR-6.4")
@pytest.mark.parametrize(
    ("state", "read", "write"),
    [
        ("ok", FIXTURE_TOKEN, FIXTURE_TOKEN),
        ("readonly", FIXTURE_TOKEN, ErrorCode.INSUFFICIENT_SCOPE),
        ("none", ErrorCode.AUTH_REQUIRED, ErrorCode.AUTH_REQUIRED),
        ("expired", ErrorCode.AUTH_REQUIRED, ErrorCode.AUTH_REQUIRED),
    ],
)
def test_fixture_manager_states(tmp_path, state, read, write):
    fm = FixtureTokenManager(Settings(_env_file=None, mode="fixture", data_dir=tmp_path, fixture_auth=state))
    for level, expected in (("read", read), ("write", write)):
        if isinstance(expected, ErrorCode):
            with pytest.raises(YviError) as info:
                fm.access_token(level)
            assert info.value.code is expected
        else:
            assert fm.access_token(level) == expected
    assert fm.status().authorised is (state in ("ok", "readonly"))
    assert FIXTURE_TOKEN not in fm.status().model_dump_json()


@pytest.mark.req("FR-6.3", "CON-5")
def test_fixture_expired_mentions_7_days(tmp_path):
    fm = FixtureTokenManager(
        Settings(_env_file=None, mode="fixture", data_dir=tmp_path, fixture_auth="expired")
    )
    with pytest.raises(YviError) as info:
        fm.access_token()
    assert "7 days" in str(info.value)


@pytest.mark.req("FR-6.4", "FR-6.2")
def test_fixture_manager_misc(tmp_path):
    s = Settings(
        _env_file=None, mode="fixture", data_dir=tmp_path, fixture_user="nochannel", fixture_auth="readonly"
    )
    fm = FixtureTokenManager(s)
    assert fm.status().has_channel is False and fm.status().scopes == [SCOPE_READ]
    assert fm.login().authorised is True
    fm.set_has_channel(True)
    with pytest.raises(YviError):
        fm.ensure_write_scope()
    assert fm.logout(purge=lambda: 3) == {"had_token": True, "revoked": False, "purged": 3}
