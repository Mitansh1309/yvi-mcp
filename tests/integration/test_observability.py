"""Every tool call writes one structured log line with the B4 fields (NFR-QUAL-7)."""

# Owner: PK, Day 7

import json
import logging

import pytest

from yvi_mcp.config import Settings
from yvi_mcp.logging_setup import LOGGER_NAME, configure_logging

pytestmark = pytest.mark.anyio

VIDEO = "LA000000001"
CHANNEL = f"UCLA{1:020d}"
REQUIRED = {"tool", "call_id", "duration_ms", "cache_hit", "quota_units", "quota_search"}

# One cheap, valid call per tool, in this order. A new tool must be added here, or
# test_every_tool_is_covered fails. analyse_playlist and create_playlist use the plan made just before.
CALLS: dict[str, dict] = {
    "resolve_input": {"ref": f"https://www.youtube.com/watch?v={VIDEO}"},
    "get_video_details": {"refs": [VIDEO]},
    "get_channel_details": {"ref": CHANNEL, "recent_uploads": 3},
    "search_videos": {"query": "linear algebra", "max_results": 5},
    "get_quota_status": {},
    "find_similar_videos": {"video_ref": VIDEO, "max_results": 3},
    "auth_status": {},
    "find_similar_channels": {"channel_ref": CHANNEL, "max_results": 3},
    "recommend_videos": {"max_results": 3},
    "analyse_engagement": {"top_k": 3},
    "plan_playlist": {"request": "1 hour of linear algebra"},
    "analyse_playlist": {},  # filled from the plan_playlist result
    "create_playlist": {},  # filled from the plan_playlist result
}
# Calls that fail on purpose, so the error_code field is checked too.
FAILING: list[tuple[str, dict, str]] = [
    ("resolve_input", {"ref": "not a youtube link"}, "INVALID_INPUT"),
    ("get_channel_details", {"ref": f"UCZZ{9:020d}"}, "NOT_FOUND"),
]


@pytest.fixture
def log_path(tmp_path):
    """Log to a file like the server does; restore the logger afterwards so other tests keep caplog."""
    path = tmp_path / "logs" / "yvi.jsonl"
    yield path
    logger = logging.getLogger(LOGGER_NAME)
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()
    logger.propagate = True
    logger.setLevel(logging.NOTSET)


def _settings(tmp_path, log_path) -> Settings:
    return Settings(_env_file=None, mode="fixture", data_dir=tmp_path, read_only=False, log_file=log_path)


def _tool_lines(log_path) -> list[dict]:
    lines = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return [line for line in lines if line.get("event") == "tool_call"]


async def _call(client, name: str, args: dict):
    return await client.call_tool(name, args)


@pytest.mark.req("NFR-QUAL-7")
async def test_every_tool_is_covered(mcp_client):
    names = {tool.name for tool in (await mcp_client.list_tools()).tools}
    assert names == set(CALLS), "add one call per new tool to CALLS"


@pytest.mark.req("NFR-QUAL-7", "IR-4")
async def test_each_tool_call_logs_the_required_fields(tmp_path, log_path, client_for):
    settings = _settings(tmp_path, log_path)
    configure_logging(settings)
    plan: dict = {}
    async with client_for(settings) as (client, _):
        for name, args in CALLS.items():
            if name == "analyse_playlist":
                args = {"plan_id": plan["plan_id"]}
            elif name == "create_playlist":
                args = {"plan_id": plan["plan_id"], "confirmation_token": plan["confirmation_token"]}
            result = await _call(client, name, args)
            assert result.isError is False, (name, result.content)
            if name == "plan_playlist":
                plan.update(result.structuredContent)

    lines = _tool_lines(log_path)
    assert {line["tool"] for line in lines} == set(CALLS)
    assert len(lines) == len(CALLS)
    for line in lines:
        missing = REQUIRED - line.keys()
        assert not missing, (line["tool"], missing)
        assert len(line["call_id"]) >= 8
        assert isinstance(line["duration_ms"], int | float) and line["duration_ms"] >= 0
        assert isinstance(line["cache_hit"], bool)
        assert isinstance(line["quota_units"], int) and isinstance(line["quota_search"], int)
        assert line.get("error_code") is None
        assert line["level"] == "INFO"
    assert len({line["call_id"] for line in lines}) == len(lines)  # one id per call
    searched = {line["tool"] for line in lines if line["quota_search"] > 0}
    assert "search_videos" in searched


@pytest.mark.req("NFR-QUAL-7", "IR-9")
async def test_a_failed_call_logs_its_error_code(tmp_path, log_path, client_for):
    settings = _settings(tmp_path, log_path)
    configure_logging(settings)
    async with client_for(settings) as (client, _):
        for name, args, code in FAILING:
            result = await _call(client, name, args)
            assert result.isError is True and code in result.content[0].text

    lines = _tool_lines(log_path)
    assert [(line["tool"], line["error_code"]) for line in lines] == [(n, c) for n, _, c in FAILING]
    for line in lines:
        assert REQUIRED <= line.keys()
        assert line["level"] == "WARNING"


@pytest.mark.req("NFR-QUAL-7", "NFR-SAFE-5")
async def test_create_playlist_refusals_are_logged(tmp_path, log_path, client_for):
    """Refusals happen before the service runs, but still get one tool_call line, with no quota used."""
    read_only = _settings(tmp_path / "ro", log_path).model_copy(update={"read_only": True})
    writable = _settings(tmp_path / "rw", log_path)
    configure_logging(writable)
    async with client_for(read_only) as (client, _):
        result = await _call(client, "create_playlist", {"plan_id": "x", "confirmation_token": "y"})
        assert result.content[0].text.startswith("INSUFFICIENT_SCOPE: ")
    async with client_for(writable) as (client, _):
        result = await _call(client, "create_playlist", {"plan_id": "missing", "confirmation_token": "y"})
        assert result.content[0].text.startswith("CONFIRMATION_REQUIRED: ")

    lines = _tool_lines(log_path)
    assert [(line["tool"], line["error_code"]) for line in lines] == [
        ("create_playlist", "INSUFFICIENT_SCOPE"),
        ("create_playlist", "CONFIRMATION_REQUIRED"),
    ]
    for line in lines:
        assert REQUIRED <= line.keys() and line["quota_units"] == 0 and line["level"] == "WARNING"
