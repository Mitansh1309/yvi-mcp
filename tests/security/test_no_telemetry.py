"""No data goes anywhere except Google (NFR-SEC-8).

``httpx.Client.send`` and ``requests.Session.send`` are wrapped to record every outgoing host. The app then
runs every tool in live mode (simulated Google, see security_support.py), refreshes an expired sign-in
(google-auth uses requests) and signs out (revoke over httpx). Only Google's API and sign-in hosts may
appear. Requests to anything other than the simulated API are answered locally, so nothing reaches the
network.
"""

# Owner: PK, Day 8

import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest
import requests
import security_support as sec

from yvi_mcp.auth.manager import TokenManager

pytestmark = pytest.mark.anyio

ALLOWED_HOSTS = {"www.googleapis.com", "oauth2.googleapis.com", "accounts.google.com"}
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


@pytest.fixture
def hosts(monkeypatch):
    """Every host the process contacts through httpx or requests."""
    seen: list[str] = []
    real_httpx_send = httpx.Client.send

    def httpx_send(self, request, *args, **kwargs):
        seen.append(request.url.host)
        if isinstance(self._transport, httpx.MockTransport):  # the simulated YouTube API
            return real_httpx_send(self, request, *args, **kwargs)
        return httpx.Response(200, json={}, request=request)  # e.g. the revoke call: answered offline

    def requests_send(self, request, **kwargs):
        seen.append(requests.utils.urlparse(request.url).hostname)
        response = requests.Response()
        response.status_code = 200
        response.headers["content-type"] = "application/json"
        expiry = (datetime.now(UTC) + timedelta(hours=1)).isoformat()
        response._content = json.dumps(
            {"access_token": "TEST-new-access", "expires_in": 3600, "expiry": expiry}
        ).encode()
        response.url = request.url
        response.request = request
        return response

    monkeypatch.setattr(httpx.Client, "send", httpx_send)
    monkeypatch.setattr(requests.Session, "send", requests_send)
    return seen


@pytest.mark.req("NFR-SEC-8")
async def test_every_tool_talks_only_to_google(tmp_path, isolated_env, hosts):
    async with sec.live_over_fixture(sec.live_settings(tmp_path)) as (client, _):
        results = await sec.call_every_tool(client)
    assert all(not r.isError for r in results.values())
    assert set(hosts) == {"www.googleapis.com"}
    assert len(hosts) > 20


@pytest.mark.req("NFR-SEC-8", "FR-6.3", "FR-6.5")
def test_sign_in_refresh_and_sign_out_talk_only_to_google(tmp_path, isolated_env, hosts):
    secrets = tmp_path / "client_secret_TEST.json"
    secrets.write_text(json.dumps({"installed": {"client_id": CLIENT_ID, "client_secret": "TEST-x"}}))
    settings = sec.live_settings(tmp_path, client_secrets=secrets)
    expired = (datetime.now(UTC) - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    store = MemoryStore(
        {
            "token": "TEST-old-access",
            "refresh_token": "TEST-refresh",
            "token_uri": "https://oauth2.googleapis.com/token",
            "client_id": CLIENT_ID,
            "scopes": ["https://www.googleapis.com/auth/youtube.readonly"],
            "expiry": expired,
        }
    )
    manager = TokenManager(settings, store=store)
    assert manager.access_token("read") == "TEST-new-access"  # refreshed through requests
    manager.logout()  # revoked through httpx
    assert hosts == ["oauth2.googleapis.com", "oauth2.googleapis.com"]
    assert set(hosts) <= ALLOWED_HOSTS
