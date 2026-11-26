import pytest

pytestmark = pytest.mark.anyio


@pytest.mark.req("IR-7")
async def test_prompts_are_listed_with_arguments(mcp_client):
    prompts = {p.name: p for p in (await mcp_client.list_prompts()).prompts}
    assert set(prompts) == {"build_playlist", "explain_similarity"}
    build = {a.name: a.required for a in prompts["build_playlist"].arguments}
    assert build == {"topic": True, "hours": False}
    assert {a.name for a in prompts["explain_similarity"].arguments} == {"video_ref"}


@pytest.mark.req("IR-7", "FR-5.7")
async def test_build_playlist_renders(mcp_client):
    result = await mcp_client.get_prompt("build_playlist", {"topic": "linear algebra", "hours": "2"})
    assert len(result.messages) == 1 and result.messages[0].role == "user"
    text = result.messages[0].content.text
    assert '"linear algebra"' in text and "2 hour(s)" in text
    for asked in ("Maximum length", "Language", "Privacy"):
        assert asked in text
    assert text.index("`plan_playlist`") < text.index("`create_playlist`")
    assert "said yes" in text  # never create without explicit confirmation


@pytest.mark.req("IR-7")
async def test_build_playlist_default_hours(mcp_client):
    result = await mcp_client.get_prompt("build_playlist", {"topic": "pasta"})
    assert "about 1 hour(s) long" in result.messages[0].content.text


@pytest.mark.req("IR-7", "FR-1.6")
async def test_explain_similarity_renders(mcp_client):
    result = await mcp_client.get_prompt("explain_similarity", {"video_ref": "LA000000001"})
    text = result.messages[0].content.text
    assert "`find_similar_videos`" in text and "video_ref='LA000000001'" in text
    assert "reasons" in text and "views or likes" in text
