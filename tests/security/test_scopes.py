"""Least privilege: sign-in asks for youtube.readonly; the write scope only when needed (IR-14, NFR-SEC-1).

The real ``run_consent`` runs with Google's ``InstalledAppFlow`` replaced by a recorder, so the test sees
exactly which scopes and options would be sent to Google's consent page.
"""

# Owner: PK, Day 8

import json

import pytest

from yvi_mcp.auth.manager import TokenManager
from yvi_mcp.auth.oauth import SCOPE_READ, SCOPE_WRITE
from yvi_mcp.config import Settings
from yvi_mcp.errors import ErrorCode, YviError

ALLOWED_SCOPES = {SCOPE_READ, SCOPE_WRITE}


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


class Creds:
    def __init__(self, scopes):
        self.scopes = list(scopes)

    def to_json(self):
        return json.dumps(
            {
                "token": "TEST-access",
                "refresh_token": "TEST-refresh",
                "token_uri": "https://oauth2.googleapis.com/token",
                "client_id": "TEST-client.apps.googleusercontent.com",
                "scopes": self.scopes,
                "expiry": "2030-01-01T00:00:00Z",
            }
        )


class FlowRecorder:
    """Stands in for google_auth_oauthlib's InstalledAppFlow and records every consent request."""

    requests: list[dict] = []

    def __init__(self, scopes):
        self.scopes = scopes

    @classmethod
    def from_client_secrets_file(cls, path, scopes, **kwargs):
        cls.requests.append({"scopes": list(scopes), "flow_kwargs": kwargs})
        return cls(scopes)

    def run_local_server(self, **kwargs):
        self.requests[-1]["server_kwargs"] = kwargs
        return Creds(self.scopes)  # the user grants what was asked


@pytest.fixture
def flow(monkeypatch):
    from google_auth_oauthlib import flow as google_flow

    FlowRecorder.requests = []
    monkeypatch.setattr(google_flow, "InstalledAppFlow", FlowRecorder)
    return FlowRecorder


@pytest.fixture
def settings(tmp_path, isolated_env):
    secrets = tmp_path / "client_secret_TEST.json"
    secrets.write_text(json.dumps({"installed": {"client_id": "TEST-client", "client_secret": "TEST-x"}}))
    return Settings(_env_file=None, mode="live", data_dir=tmp_path, client_secrets=secrets)


@pytest.mark.req("IR-14", "NFR-SEC-1", "FR-6.1")
def test_login_asks_only_for_read(settings, flow):
    store = MemoryStore()
    status = TokenManager(settings, store=store).login(show_url=False)
    [request] = flow.requests
    assert request["scopes"] == [SCOPE_READ]
    assert status.scopes == [SCOPE_READ]
    assert store.data["scopes"] == [SCOPE_READ]


@pytest.mark.req("IR-14", "FR-6.2")
def test_login_write_adds_only_the_youtube_scope(settings, flow):
    TokenManager(settings, store=MemoryStore()).login(write=True, show_url=False)
    [request] = flow.requests
    assert set(request["scopes"]) == ALLOWED_SCOPES


@pytest.mark.req("IR-14", "FR-6.2", "NFR-SEC-1")
def test_write_scope_is_requested_incrementally_on_first_write(settings, flow):
    store = MemoryStore()
    manager = TokenManager(settings, store=store)
    manager.login(show_url=False)
    with pytest.raises(YviError) as err:
        manager.access_token("write")  # a read-only sign-in cannot write
    assert err.value.code is ErrorCode.INSUFFICIENT_SCOPE

    manager.ensure_write_scope(timeout_s=5)
    assert [r["scopes"] for r in flow.requests] == [[SCOPE_READ], [SCOPE_READ, SCOPE_WRITE]]
    assert set(store.data["scopes"]) == ALLOWED_SCOPES

    manager.ensure_write_scope(timeout_s=5)  # already granted: no new consent
    assert len(flow.requests) == 2


@pytest.mark.req("IR-13", "IR-14", "NFR-SEC-1")
def test_consent_uses_pkce_loopback_and_never_more_than_two_scopes(settings, flow):
    manager = TokenManager(settings, store=MemoryStore())
    manager.login(show_url=False)
    manager.ensure_write_scope(timeout_s=5)
    for request in flow.requests:
        assert set(request["scopes"]) <= ALLOWED_SCOPES
        assert request["flow_kwargs"] == {"autogenerate_code_verifier": True}  # PKCE
        server = request["server_kwargs"]
        assert server["host"] == "localhost" and server["port"] == 0  # loopback, random port
        assert server["include_granted_scopes"] == "true" and server["access_type"] == "offline"
