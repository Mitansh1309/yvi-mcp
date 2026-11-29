"""scripts/gen_tool_reference.py: --check catches a stale file; every tool needs error and quota rows."""

# Owner: MS, Day 7

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _load():
    spec = importlib.util.spec_from_file_location(
        "gen_tool_reference", ROOT / "scripts" / "gen_tool_reference.py"
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules["gen_tool_reference"] = module
    spec.loader.exec_module(module)
    return module


gen = _load()


def _tool(name: str):
    return SimpleNamespace(
        name=name,
        description="Does a thing. Costs nothing.",
        annotations=None,
        inputSchema={"properties": {"n": {"type": "integer", "minimum": 1, "maximum": 5, "default": 2}}},
        outputSchema={"title": "R", "properties": {"summary": {"type": "string"}}},
    )


@pytest.mark.req("SE-7")
def test_check_fails_when_the_file_is_stale(tmp_path, monkeypatch):
    out = tmp_path / "tool-reference.md"
    monkeypatch.setattr(gen, "OUTPUT", out)
    monkeypatch.setattr(gen, "collect", lambda: _async("fresh text\n"))
    out.write_text("old text\n", encoding="utf-8")
    assert gen.main(["--check"]) == 1
    out.write_text("fresh text\r\n", encoding="utf-8", newline="")  # CRLF checkout on Windows still matches
    assert gen.main(["--check"]) == 0


async def _async(value):
    return value


@pytest.mark.req("SE-7")
def test_a_tool_without_error_or_quota_rows_stops_the_generator():
    with pytest.raises(SystemExit, match="brand_new_tool"):
        gen.render([_tool("brand_new_tool")], [], [], [])


@pytest.mark.req("SE-7", "IR-1")
def test_parameter_table_shows_type_default_and_range():
    text = gen.render([_tool("auth_status")], [], [], [])
    assert "| `n` | int | `2` | 1 ≤ x ≤ 5 |  |" in text
    assert "**Output:** `R`: `summary` (str)" in text
    assert "**Quota estimate (B7):** 0 search calls, 0 units." in text
