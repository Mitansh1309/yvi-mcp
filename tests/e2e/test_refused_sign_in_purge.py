"""A refused sign-in purges cached personal data, wherever it is detected (NFR-SEC-6).

Found by SS in the Day 11 acceptance run: ``recommend_videos`` and ``analyse_engagement`` check the sign-in
before any API call, so the refusal never reached the caching transport and the personal rows stayed on disk.
"""

import pytest

from yvi_mcp.config import Settings

pytestmark = pytest.mark.anyio


def _user_rows(ctx) -> int:
    return ctx.cache.conn.execute("SELECT COUNT(*) FROM cache WHERE user_scoped = 1").fetchone()[0]


@pytest.mark.req("NFR-SEC-6")
@pytest.mark.parametrize("tool", ["recommend_videos", "analyse_engagement"])
@pytest.mark.parametrize("auth", ["expired", "none"])
async def test_a_refused_sign_in_in_a_tool_purges_personal_data(client_for, tmp_path, tool, auth):
    settings = Settings(_env_file=None, mode="fixture", data_dir=tmp_path, fixture_auth=auth)
    async with client_for(settings) as (client, ctx):
        ctx.cache.put("liked", "videos.list", True, {"items": [{"id": "LA000000001"}]})
        ctx.cache.put("public", "videos.list", False, {"items": [{"id": "LA000000002"}]})
        result = await client.call_tool(tool, {})
        assert result.isError is True and result.content[0].text.startswith("AUTH_REQUIRED: ")
        assert _user_rows(ctx) == 0
        assert ctx.cache.count() == 1  # public data stays


@pytest.mark.req("NFR-SEC-6")
async def test_a_valid_sign_in_keeps_personal_data(client_for, tmp_path):
    settings = Settings(_env_file=None, mode="fixture", data_dir=tmp_path, fixture_auth="ok")
    async with client_for(settings) as (client, ctx):
        ctx.cache.put("liked", "videos.list", True, {"items": [{"id": "LA000000001"}]})
        result = await client.call_tool("auth_status", {})
        assert result.isError is False
        assert _user_rows(ctx) == 1
