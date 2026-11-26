from datetime import timedelta, timezone

import pytest

from yvi_mcp.config import Settings
from yvi_mcp.server.schemas import QuotaStatus
from yvi_mcp.services.quota_status import get_quota_status

pytestmark = pytest.mark.anyio


@pytest.mark.req("FR-7.6", "FR-7.1")
async def test_status_after_two_calls(mcp_client):
    await mcp_client.call_tool("get_video_details", {"refs": ["LA000000001"]})
    await mcp_client.call_tool("search_videos", {"query": "pasta"})
    result = await mcp_client.call_tool("get_quota_status", {})
    assert result.isError is False
    status = QuotaStatus.model_validate(result.structuredContent)
    by_name = {b.name: b for b in status.buckets}
    assert status.model == "buckets" and set(by_name) == {"units", "search"}
    assert by_name["search"].used == 1 and by_name["search"].remaining == 100 - 10 - 1
    assert by_name["units"].used >= 2 and by_name["units"].reserved == 1000
    assert status.resets_at_utc.hour in (7, 8)  # midnight Pacific (PDT or PST)
    assert status.resets_at_local == status.resets_at_utc
    assert [c.tool_name for c in status.top_calls][0] == "search_videos"  # 1 search outweighs units
    assert "Resets at" in status.summary and "| search |" in status.summary
    assert status.quota.units == 0 and status.quota.search_calls == 0  # reading status is free


@pytest.mark.req("FR-7.3", "TQ-6")
async def test_zero_search_budget_refuses_before_any_call(tmp_path, client_for):
    settings = Settings(_env_file=None, mode="fixture", data_dir=tmp_path, read_only=False, budget_search=0)
    async with client_for(settings) as (client, ctx):
        result = await client.call_tool("search_videos", {"query": "linear algebra"})
        assert result.isError is True
        assert result.content[0].text.startswith("QUOTA_BUDGET_INSUFFICIENT: Estimated cost: 1 search")
        assert ctx.ledger.conn.execute("SELECT COUNT(*) FROM ledger").fetchone() == (0,)


@pytest.mark.req("FR-7.6")
def test_local_time_conversion(tmp_path):
    from yvi_mcp.server.context import build_context

    ctx = build_context(Settings(_env_file=None, mode="fixture", data_dir=tmp_path))
    ist = timezone(timedelta(hours=5, minutes=30), "IST")
    status = get_quota_status(ctx, local_tz=ist)
    assert status.resets_at_local.utcoffset() == timedelta(hours=5, minutes=30)
    assert status.resets_at_local.minute == 30  # 08:00 UTC → 13:30 IST in November
