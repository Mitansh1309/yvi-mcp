import pytest

from yvi_mcp.auth.manager import FIXTURE_TOKEN
from yvi_mcp.config import Settings
from yvi_mcp.server.schemas import AuthStatus

pytestmark = pytest.mark.anyio


def _settings(tmp_path, state):
    return Settings(_env_file=None, mode="fixture", data_dir=tmp_path, read_only=False, fixture_auth=state)


@pytest.mark.req("FR-6.4", "NFR-SEC-1")
async def test_signed_in(tmp_path, client_for):
    async with client_for(_settings(tmp_path, "ok")) as (client, _):
        result = await client.call_tool("auth_status", {})
    assert result.isError is False
    status = AuthStatus.model_validate(result.structuredContent)
    assert status.mode == "fixture" and status.authorised is True and status.has_channel is True
    assert "https://www.googleapis.com/auth/youtube.readonly" in status.scopes
    assert "| Signed in | yes |" in status.summary
    assert status.quota.units == 0 and status.quota.search_calls == 0
    assert FIXTURE_TOKEN not in result.model_dump_json()  # never a token, anywhere in the result


@pytest.mark.req("FR-6.4", "NFR-SEC-1")
async def test_not_signed_in(tmp_path, client_for):
    async with client_for(_settings(tmp_path, "none")) as (client, _):
        result = await client.call_tool("auth_status", {})
    status = AuthStatus.model_validate(result.structuredContent)
    assert result.isError is False and status.authorised is False and status.scopes == []
    assert "| Signed in | no |" in status.summary and "auth login" in status.summary
    assert FIXTURE_TOKEN not in result.model_dump_json()


@pytest.mark.req("FR-6.4", "IR-8")
async def test_read_only_scope_and_local_annotation(tmp_path, client_for):
    async with client_for(_settings(tmp_path, "readonly")) as (client, _):
        tools = {t.name: t for t in (await client.list_tools()).tools}
        result = await client.call_tool("auth_status", {})
    assert tools["auth_status"].annotations.openWorldHint is False
    status = AuthStatus.model_validate(result.structuredContent)
    assert status.scopes == ["https://www.googleapis.com/auth/youtube.readonly"]
    assert "| Scopes | youtube.readonly |" in status.summary
