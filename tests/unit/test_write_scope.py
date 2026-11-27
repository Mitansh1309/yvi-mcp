import json
import threading

import pytest

from yvi_mcp.auth.manager import FixtureTokenManager, TokenManager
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
    def __init__(self, scopes):
        self.scopes = scopes

    def to_json(self):
        return json.dumps(
            {
                "token": "TEST-access-2",
                "refresh_token": "TEST-refresh-2",
                "token_uri": "https://oauth2.googleapis.com/token",
                "client_id": CLIENT_ID,
                "scopes": self.scopes,
                "expiry": "2030-01-01T00:00:00Z",
            }
        )


class Consent:
    """Mocked browser consent. ``block`` makes it wait (a user who never answers)."""

    def __init__(self, granted=None, error=None, block=False):
        self.granted, self.error = granted, error
        self.release = threading.Event()
        self.block = block
        self.calls = []

    def __call__(self, client_secrets, scopes, timeout_s, show_url=False):
        self.calls.append({"scopes": scopes, "show_url": show_url, "thread": threading.current_thread().name})
        if self.block:
            self.release.wait(5)
        if self.error:
            raise self.error
        return FakeCreds(self.granted or scopes)


def _manager(tmp_path, consent, scopes=(SCOPE_READ,), signed_in=True):
    data = None
    if signed_in:
        data = {"token": "TEST-access-1", "refresh_token": "TEST-refresh-1", "client_id": CLIENT_ID}
        data |= {"scopes": list(scopes), "has_channel": True, "expiry": "2030-01-01T00:00:00Z"}
    store = MemoryStore(data)
    settings = Settings(_env_file=None, mode="live", data_dir=tmp_path)
    return TokenManager(settings, store, consent=consent), store


@pytest.mark.req("FR-6.2", "IR-14")
def test_missing_write_scope_runs_incremental_consent_and_merges_scopes(tmp_path):
    consent = Consent(granted=[SCOPE_WRITE])  # Google may return only the newly granted scope
    m, store = _manager(tmp_path, consent)
    m.ensure_write_scope()
    assert len(consent.calls) == 1
    call = consent.calls[0]
    assert call["scopes"] == [SCOPE_READ, SCOPE_WRITE] and call["show_url"] is False  # IR-19: no stdout
    assert call["thread"].startswith("yvi-consent")  # runs in a worker thread
    assert store.data["scopes"] == sorted([SCOPE_READ, SCOPE_WRITE])
    assert store.data["has_channel"] is True
    m.ensure_write_scope()  # already granted: no second consent
    assert len(consent.calls) == 1


@pytest.mark.req("FR-6.2")
def test_consent_timeout_is_insufficient_scope(tmp_path):
    consent = Consent(block=True)
    m, store = _manager(tmp_path, consent)
    try:
        with pytest.raises(YviError) as raised:
            m.ensure_write_scope(timeout_s=0.2)
    finally:
        consent.release.set()
    err = raised.value
    assert err.code is ErrorCode.INSUFFICIENT_SCOPE
    assert err.hint == "Run: uv run yvi-mcp auth login --write" and "0.2 s" in err.message
    assert store.data["scopes"] == [SCOPE_READ]  # nothing saved


@pytest.mark.req("FR-6.2")
@pytest.mark.parametrize(
    "consent",
    [
        Consent(error=YviError(ErrorCode.AUTH_REQUIRED, "access_denied", hint="x")),
        Consent(granted=[SCOPE_READ]),
    ],
    ids=["denied", "granted-without-write"],
)
def test_denial_is_insufficient_scope(tmp_path, consent):
    m, store = _manager(tmp_path, consent)
    with pytest.raises(YviError) as raised:
        m.ensure_write_scope()
    assert raised.value.code is ErrorCode.INSUFFICIENT_SCOPE
    assert raised.value.hint == "Run: uv run yvi-mcp auth login --write"
    assert store.data["scopes"] == [SCOPE_READ]


@pytest.mark.req("FR-6.2", "FR-6.3")
def test_not_signed_in_is_auth_required_without_consent(tmp_path):
    consent = Consent()
    m, _ = _manager(tmp_path, consent, signed_in=False)
    with pytest.raises(YviError) as raised:
        m.ensure_write_scope()
    assert raised.value.code is ErrorCode.AUTH_REQUIRED and consent.calls == []


@pytest.mark.req("FR-6.2")
@pytest.mark.parametrize(("state", "code"), [("readonly", ErrorCode.INSUFFICIENT_SCOPE), ("ok", None)])
def test_fixture_states(tmp_path, state, code):
    m = FixtureTokenManager(Settings(_env_file=None, mode="fixture", data_dir=tmp_path, fixture_auth=state))
    if code is None:
        m.ensure_write_scope()
        return
    with pytest.raises(YviError) as raised:
        m.ensure_write_scope()
    assert raised.value.code is code and "auth login --write" in raised.value.hint
