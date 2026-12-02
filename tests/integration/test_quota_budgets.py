"""SRS Table 7 quota limits from real per-call ledger entries in fixture mode."""

import pytest

pytestmark = pytest.mark.anyio

_SEED = "LA000000001"
_PLAN = {
    "topic": "linear algebra",
    "total_duration_minutes": 60,
    "max_video_minutes": 15,
    "max_videos": 10,
    "seed_video_id": _SEED,
}


async def _measured_call(client, ctx, name, args):
    conn = ctx.ledger.conn
    (last_id,) = conn.execute("SELECT COALESCE(MAX(id), 0) FROM ledger").fetchone()
    result = await client.call_tool(name, args)
    assert not result.isError, result.content
    data = result.structuredContent
    rows = conn.execute("SELECT DISTINCT call_id, tool_name FROM ledger WHERE id > ?", (last_id,)).fetchall()
    if rows:
        ((call_id, tool_name),) = rows
        assert call_id and tool_name == name
        assert ctx.ledger.usage_for_call(call_id) == data["quota"]
    else:
        assert all(data["quota"][key] == 0 for key in ("units", "search_calls", "cache_hits"))
    return data


@pytest.mark.req("NFR-PERF-6")
@pytest.mark.parametrize(
    ("name", "args", "search_limit", "unit_limit"),
    [
        ("find_similar_videos", {"video_ref": _SEED}, 3, 10),
        ("find_similar_channels", {"channel_ref": f"UCLA{1:020d}"}, 3, 60),
        ("recommend_videos", {}, 3, 40),
        ("analyse_engagement", {}, 0, 50),
        ("plan_playlist", {"request": "one hour of linear algebra"}, 5, 20),
        ("create_playlist", {}, 0, 550),
    ],
)
async def test_operation_stays_within_table_7_budget(
    settings_fixture, client_for, name, args, search_limit, unit_limit
):
    async with client_for(settings_fixture) as (client, ctx):
        if name == "create_playlist":
            plan = await _measured_call(client, ctx, "plan_playlist", _PLAN)
            assert len(plan["items"]) == 10
            args = {"plan_id": plan["plan_id"], "confirmation_token": plan["confirmation_token"]}
        data = await _measured_call(client, ctx, name, args)
        assert data["quota"]["search_calls"] <= search_limit
        assert data["quota"]["units"] <= unit_limit
        if name == "create_playlist":
            assert data["inserted"] == 10 and data["quota"]["units"] == 550


@pytest.mark.req("NFR-PERF-6", "SK-1.3", "SK-1.5", "FR-5.10")
async def test_full_skill_flow_respects_search_read_and_creation_budgets(settings_fixture, client_for):
    async with client_for(settings_fixture) as (client, ctx):
        details = await _measured_call(client, ctx, "get_video_details", {"refs": [_SEED]})
        seed_id = details["videos"][0]["id"]
        similar = await _measured_call(client, ctx, "find_similar_videos", {"video_ref": seed_id})
        plan = await _measured_call(client, ctx, "plan_playlist", _PLAN | {"seed_video_id": seed_id})
        assert len(plan["items"]) == 10
        created = await _measured_call(
            client,
            ctx,
            "create_playlist",
            {"plan_id": plan["plan_id"], "confirmation_token": plan["confirmation_token"]},
        )
        analysis = await _measured_call(client, ctx, "analyse_playlist", {"playlist_ref": created["url"]})

    assert similar["items"]
    assert analysis["count"] == created["inserted"] == 10
    assert analysis["total_duration_s"] == plan["total_duration_s"]
    reads = (details, similar, plan, analysis)
    assert sum(result["quota"]["units"] for result in reads) <= 60
    assert created["quota"]["units"] == plan["estimated_creation_cost"]["units"] == 50 + 50 * 10
    search = sum(result["quota"]["search_calls"] for result in (*reads, created))
    assert search <= 8
    assert ctx.ledger.usage() == {
        "search": search,
        "units": sum(result["quota"]["units"] for result in (*reads, created)),
    }
