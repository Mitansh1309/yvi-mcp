import json
import logging
from datetime import UTC, datetime

import pytest
from mcp.server.fastmcp.exceptions import ToolError

from yvi_mcp.config import Settings
from yvi_mcp.errors import ErrorCode, YviError
from yvi_mcp.logging_setup import LOGGER_NAME, configure_logging
from yvi_mcp.providers.base import ApiCall, FixedClock
from yvi_mcp.runtime import current_call
from yvi_mcp.server.context import build_context
from yvi_mcp.server.runner import run_tool
from yvi_mcp.server.schemas import SearchResult


class StubTransport:
    def __init__(self):
        self.calls = []

    def send(self, call: ApiCall) -> dict:
        self.calls.append(call)
        return {"items": []}


@pytest.fixture
def ctx(tmp_path):
    settings = Settings(_env_file=None, mode="live", data_dir=tmp_path, api_key="TEST-key")
    context = build_context(
        settings, FixedClock(datetime(2026, 11, 20, 12, tzinfo=UTC)), base_transport=StubTransport()
    )
    configure_logging(settings)
    yield context
    for handler in list(logging.getLogger(LOGGER_NAME).handlers):
        handler.close()
        logging.getLogger(LOGGER_NAME).removeHandler(handler)


def tool_lines(err: str) -> list[dict]:
    return [json.loads(line) for line in err.splitlines() if '"tool_call"' in line]


@pytest.mark.req("TQ-6", "FR-7.3")
def test_guard_rejects_before_fn_runs(tmp_path, capsys):
    settings = Settings(_env_file=None, mode="live", data_dir=tmp_path, api_key="TEST-key", budget_search=0)
    stub = StubTransport()
    context = build_context(settings, base_transport=stub)
    ran = []
    with pytest.raises(ToolError) as info:
        run_tool(context, "search_videos", {"query": "x"}, lambda: ran.append(1) or SearchResult())
    assert str(info.value).startswith("QUOTA_BUDGET_INSUFFICIENT: Estimated cost: 1 search + 2 units.")
    assert ran == [] and stub.calls == []


@pytest.mark.req("IR-4", "IR-9")
def test_yvi_error_becomes_tool_error_text(ctx, capsys):
    def fail():
        raise YviError(ErrorCode.NOT_FOUND, "Video not found", hint="Check the ID")

    with pytest.raises(ToolError) as info:
        run_tool(ctx, "get_video_details", {"refs": ["x"]}, fail)
    assert str(info.value) == "NOT_FOUND: Video not found Next step: Check the ID"
    (line,) = tool_lines(capsys.readouterr().err)
    assert line["error_code"] == "NOT_FOUND" and line["level"] == "WARNING"


@pytest.mark.req("IR-4", "IR-9")
def test_unexpected_error_is_upstream_with_ref_and_no_trace(ctx, capsys):
    def boom():
        raise KeyError("internal detail")

    with pytest.raises(ToolError) as info:
        run_tool(ctx, "search_videos", {}, boom)
    text = str(info.value)
    assert text.startswith("UPSTREAM_ERROR: Unexpected internal error (ref ")
    assert text.endswith("Next step: retry, or report the ref.")
    assert "internal detail" not in text and "Traceback" not in text
    err = capsys.readouterr().err
    (line,) = tool_lines(err)
    assert line["error_code"] == "UPSTREAM_ERROR"
    assert line["call_id"] in text  # the ref matches the logged call id
    assert "KeyError" in err  # stack trace goes to the log


@pytest.mark.req("FR-7.1", "NFR-QUAL-7")
def test_quota_filled_and_one_log_line(ctx, capsys):
    seen = {}

    def fn():
        seen["call"] = current_call.get()
        ctx.provider.search("linear algebra", "video")
        ctx.provider.videos(["LA000000001"])
        return SearchResult(summary="ok")

    result = run_tool(ctx, "search_videos", {"query": "linear algebra", "fresh": True}, fn)
    assert result.quota.units == 1 and result.quota.search_calls == 1 and result.quota.cache_hits == 0
    assert seen["call"].tool_name == "search_videos" and seen["call"].fresh is True
    assert current_call.get() is None  # reset after the call
    out, err = capsys.readouterr()
    assert out == ""
    (line,) = tool_lines(err)
    assert line["tool"] == "search_videos" and line["call_id"] == seen["call"].call_id
    assert (line["quota_units"], line["quota_search"], line["cache_hit"], line["error_code"]) == (
        1,
        1,
        False,
        None,
    )
    assert line["duration_ms"] >= 0


@pytest.mark.req("IR-9")
def test_tool_error_from_fn_passes_through(ctx):
    def fn():
        raise ToolError("CONFIRMATION_REQUIRED: x Next step: y")

    with pytest.raises(ToolError) as info:
        run_tool(ctx, "auth_status", {}, fn)
    assert str(info.value).startswith("CONFIRMATION_REQUIRED")
