"""Shared helpers for the security suite (TQ SEC). Everything runs offline. Import: ``import
security_support``.

``live_over_fixture`` builds the server in **live** mode, so the real ``LiveTransport`` adds the API key to
each request and sends the Bearer token for user-scoped calls over a real ``httpx.Client``. The client's
transport is an ``httpx.MockTransport`` that answers from the fixture corpus as ``www.googleapis.com``
would. Secrets and network checks therefore see the same requests live mode makes, without touching the
network.
"""

# Owner: PK, Day 8

from __future__ import annotations

import contextlib
import json

import httpx
from mcp.shared.memory import create_connected_server_and_client_session

from yvi_mcp.auth.manager import FIXTURE_TOKEN, FixtureTokenManager
from yvi_mcp.config import Settings
from yvi_mcp.errors import YviError
from yvi_mcp.providers.base import ApiCall
from yvi_mcp.server.app import create_app
from yvi_mcp.server.context import build_context
from yvi_mcp.transports.fixture import FixtureTransport
from yvi_mcp.transports.live import BASE_URL, LiveTransport

FAKE_API_KEY = "TEST-AIzaFAKEkey-0123456789abcdefghijklmnop"  # allow-listed in .gitleaks.toml (TEST-)
SECRETS = (FAKE_API_KEY, FIXTURE_TOKEN)
VIDEO = "LA000000001"
CHANNEL = f"UCLA{1:020d}"

# One valid call per tool. analyse_playlist and create_playlist use the plan made by plan_playlist.
EVERY_TOOL: dict[str, dict] = {
    "resolve_input": {"ref": "@la_channel1"},
    "get_video_details": {"refs": [VIDEO]},
    "get_channel_details": {"ref": CHANNEL, "recent_uploads": 3},
    "search_videos": {"query": "linear algebra", "max_results": 5},
    "find_similar_videos": {"video_ref": VIDEO, "max_results": 3},
    "find_similar_channels": {"channel_ref": CHANNEL, "max_results": 3},
    "recommend_videos": {"max_results": 3},
    "analyse_engagement": {"top_k": 3},
    "plan_playlist": {"request": "1 hour of linear algebra"},
    "analyse_playlist": {},
    "create_playlist": {},
    "get_quota_status": {},
    "auth_status": {},
}


def _api_call(request: httpx.Request) -> ApiCall:
    resource = request.url.path.rsplit("/", 1)[-1]
    method = "insert" if request.method == "POST" else "list"
    params = {k: v for k, v in request.url.params.items() if k != "key"}
    body = json.loads(request.content) if request.content else None
    return ApiCall(
        api_method=f"{resource}.{method}",
        http_method=request.method,
        path=f"/{resource}",
        params=params,
        body=body,
        user_scoped="authorization" in request.headers,
    )


def simulated_google(
    fixture: FixtureTransport, seen: list[httpx.Request] | None = None
) -> httpx.MockTransport:
    """An httpx transport that answers YouTube Data API requests from the fixture corpus."""

    def handler(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        try:
            return httpx.Response(200, json=fixture.send(_api_call(request)))
        except YviError as err:
            status = int(err.details.get("http_status", 400))
            reason = err.api_reason or "badRequest"
            body = {"error": {"code": status, "message": reason, "errors": [{"reason": reason}]}}
            return httpx.Response(status, json=body)

    return httpx.MockTransport(handler)


def live_settings(tmp_path, **overrides) -> Settings:
    values = {"mode": "live", "api_key": FAKE_API_KEY, "data_dir": tmp_path, "read_only": False}
    return Settings(_env_file=None, **(values | overrides))


@contextlib.asynccontextmanager
async def live_over_fixture(
    settings: Settings, seen: list[httpx.Request] | None = None, fail: dict | None = None
):
    """``async with live_over_fixture(settings) as (client, ctx)``: live mode, simulated Google.

    ``fail`` makes the simulated API return errors (``{"videos.list": "backendError"}``, see fixture.py).
    """
    tokens = FixtureTokenManager(settings)  # signed in, both scopes; access_token() is FIXTURE_TOKEN
    google = simulated_google(FixtureTransport(fail=fail or {}), seen)
    http = httpx.Client(base_url=BASE_URL, transport=google)
    base = LiveTransport(settings, tokens, client=http, sleep=lambda _s: None)
    ctx = build_context(settings, base_transport=base, token_manager=tokens)
    app = create_app(settings, ctx)
    try:
        async with create_connected_server_and_client_session(app._mcp_server) as client:
            yield client, ctx
    finally:
        http.close()
        ctx.ledger.conn.close()


async def call_every_tool(client) -> dict:
    """Call each tool once (EVERY_TOOL order); returns ``{name: CallToolResult}``."""
    results = {}
    plan: dict = {}
    for name, args in EVERY_TOOL.items():
        if name == "analyse_playlist":
            args = {"plan_id": plan["plan_id"]}
        elif name == "create_playlist":
            args = {"plan_id": plan["plan_id"], "confirmation_token": plan["confirmation_token"]}
        results[name] = await client.call_tool(name, args)
        if name == "plan_playlist":
            plan.update(results[name].structuredContent or {})
    return results
