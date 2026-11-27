import json

import pytest
from mcp.shared.exceptions import McpError
from pydantic import AnyUrl

from yvi_mcp.config import Settings

pytestmark = pytest.mark.anyio

ME = ["youtube://me/subscriptions", "youtube://me/playlists", "youtube://me/liked"]


def _settings(tmp_path, **kw):
    return Settings(_env_file=None, mode="fixture", data_dir=tmp_path, **kw)


@pytest.mark.req("IR-7", "FR-3.1")
async def test_me_resources_are_listed_and_read(tmp_path, client_for):
    async with client_for(_settings(tmp_path)) as (client, _):
        listed = {str(r.uri) for r in (await client.list_resources()).resources}
        assert set(ME) <= listed
        data = {}
        for uri in ME:
            result = await client.read_resource(AnyUrl(uri))
            assert result.contents[0].mimeType == "application/json"
            data[uri] = json.loads(result.contents[0].text)
    subs, playlists, liked = (data[u] for u in ME)
    assert (len(subs), len(playlists), len(liked)) == (8, 3, 40)  # the fixture user, all under the 50 cap
    assert liked[0]["url"].startswith("https://www.youtube.com/watch?v=")
    assert playlists[0]["url"].startswith("https://www.youtube.com/playlist?list=")
    assert subs[0]["url"].startswith("https://www.youtube.com/channel/")


@pytest.mark.req("IR-7", "FR-6.3", "IR-4")
@pytest.mark.parametrize("uri", ME)
async def test_signed_out_gives_auth_required(tmp_path, client_for, uri):
    async with client_for(_settings(tmp_path, fixture_auth="none")) as (client, ctx):
        with pytest.raises(McpError) as caught:
            await client.read_resource(AnyUrl(uri))
        assert ctx.ledger.usage() == {"units": 0, "search": 0}  # refused before any request
    message = caught.value.error.message
    assert message.startswith("AUTH_REQUIRED: ") and "auth login" in message


@pytest.mark.req("IR-7", "FR-3.1")
async def test_empty_profile_gives_empty_lists(tmp_path, client_for):
    async with client_for(_settings(tmp_path, fixture_user="empty")) as (client, _):
        for uri in ME:
            result = await client.read_resource(AnyUrl(uri))
            assert json.loads(result.contents[0].text) == []
