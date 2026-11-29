"""Generate docs/tool-reference.md from the running server (SE-7, IR-1, IR-8).

Usage:
    uv run python scripts/gen_tool_reference.py           # write docs/tool-reference.md
    uv run python scripts/gen_tool_reference.py --check   # exit 1 if the file is out of date (CI, day gate)

The app is started in fixture mode with the in-memory client, and ``list_tools``, ``list_resources``,
``list_resource_templates`` and ``list_prompts`` are read from it. Per tool the page shows the
description, annotations, an input table (name, type, default, range), the output fields, the B4 error
codes and the B7 quota estimate. Error codes and quota formulas are listed below; a tool missing from
either table fails the run, so a new tool cannot ship undocumented.
"""

# Owner: MS, Day 7

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path
from typing import Any

import anyio
from mcp.shared.memory import create_connected_server_and_client_session

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "docs" / "tool-reference.md"

# Raised by run_tool / the transport chain for any call that reaches YouTube (B4, B7).
_API = ["QUOTA_BUDGET_INSUFFICIENT", "QUOTA_EXCEEDED", "RATE_LIMITED", "UPSTREAM_ERROR"]
_SIGNED_IN = ["AUTH_REQUIRED", "INSUFFICIENT_SCOPE"]

ERRORS: dict[str, list[str]] = {
    "resolve_input": ["INVALID_INPUT", "NOT_FOUND", *_API],
    "get_video_details": ["INVALID_INPUT", *_API],
    "get_channel_details": ["INVALID_INPUT", "NOT_FOUND", *_API],
    "search_videos": ["INVALID_INPUT", *_API],
    "find_similar_videos": ["INVALID_INPUT", "NOT_FOUND", "UNAVAILABLE", *_API],
    "find_similar_channels": ["INVALID_INPUT", "NOT_FOUND", "UNAVAILABLE", *_API],
    "recommend_videos": ["INVALID_INPUT", *_SIGNED_IN, *_API],
    "analyse_engagement": ["INVALID_INPUT", *_SIGNED_IN, *_API],
    "plan_playlist": ["INVALID_INPUT", "NOT_FOUND", "CONSTRAINTS_UNSATISFIABLE", *_API],
    "create_playlist": ["CONFIRMATION_REQUIRED", "INVALID_INPUT", *_SIGNED_IN, "CHANNEL_REQUIRED", *_API],
    "analyse_playlist": ["INVALID_INPUT", "NOT_FOUND", *_API],
    "get_quota_status": ["UPSTREAM_ERROR"],
    "auth_status": ["UPSTREAM_ERROR"],
}

# B7 upper bounds, as (search calls, units). The guard refuses a call whose estimate exceeds what is left.
QUOTA: dict[str, tuple[str, str]] = {
    "resolve_input": ("1 for a /c/ custom URL, else 0", "1"),
    "get_video_details": ("0", "ceil(n/50) + 1"),
    "get_channel_details": ("0", "3 + ceil(recent_uploads/50)"),
    "search_videos": ("1", "2"),
    "find_similar_videos": ("3", "10"),
    "find_similar_channels": ("3", "60"),
    "recommend_videos": ("3", "40"),
    "analyse_engagement": ("0", "50"),
    "plan_playlist": ("5", "20"),
    "create_playlist": ("0", "50 + 50 per video (0 for a replay of a finished plan)"),
    "analyse_playlist": ("0", "3"),
    "get_quota_status": ("0", "0"),
    "auth_status": ("0", "0"),
}

_HINTS = ("readOnlyHint", "destructiveHint", "idempotentHint", "openWorldHint")


def _cell(text: Any) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ").strip()


def _type(schema: dict) -> str:
    if "anyOf" in schema:
        parts = [_type(s) for s in schema["anyOf"]]
        return " \\| ".join(dict.fromkeys(parts))
    if "enum" in schema:
        return " \\| ".join(json.dumps(v) for v in schema["enum"])
    if "const" in schema:
        return json.dumps(schema["const"])
    kind = schema.get("type", "any")
    if kind == "array":
        return f"list[{_type(schema.get('items', {}))}]"
    if kind == "object" and "additionalProperties" in schema:
        return f"dict[str, {_type(schema['additionalProperties'])}]"
    if "$ref" in schema:
        return schema["$ref"].rsplit("/", 1)[-1]
    return {"integer": "int", "number": "float", "string": "str", "boolean": "bool", "null": "None"}.get(
        kind, kind
    )


def _range(schema: dict) -> str:
    bounds: list[str] = []
    for sub in [schema, *schema.get("anyOf", [])]:
        lo = sub.get("minimum")
        lo_ex = sub.get("exclusiveMinimum")
        hi = sub.get("maximum")
        if lo is not None or lo_ex is not None or hi is not None:
            left = f"{lo} ≤" if lo is not None else (f"{lo_ex} <" if lo_ex is not None else "")
            right = f"≤ {hi}" if hi is not None else ""
            bounds.append(" ".join(x for x in (left, "x", right) if x))
        if "minLength" in sub or "maxLength" in sub:
            bounds.append(f"{sub.get('minLength', 0)}–{sub.get('maxLength', '∞')} chars")
        if "minItems" in sub or "maxItems" in sub:
            bounds.append(f"{sub.get('minItems', 0)}–{sub.get('maxItems', '∞')} items")
    return ", ".join(bounds)


def _default(name: str, schema: dict, required: set[str]) -> str:
    if name in required:
        return "required"
    if "default" not in schema:
        return ""
    return f"`{json.dumps(schema['default'], ensure_ascii=False)}`"


def _params_table(schema: dict) -> str:
    props = schema.get("properties") or {}
    if not props:
        return "_No inputs._"
    required = set(schema.get("required") or [])
    rows = ["| Name | Type | Default | Range | Description |", "|---|---|---|---|---|"]
    for name, sub in props.items():
        rows.append(
            f"| `{name}` | {_type(sub)} | {_default(name, sub, required)} | {_range(sub)} "
            f"| {_cell(sub.get('description', ''))} |"
        )
    return "\n".join(rows)


def _outputs(schema: dict | None) -> str:
    if not schema:
        return "_No output schema._"
    title = schema.get("title", "Result")
    fields = ", ".join(f"`{name}` ({_type(sub)})" for name, sub in (schema.get("properties") or {}).items())
    return f"`{title}`: {fields}"


def _annotations(tool) -> str:
    ann = tool.annotations
    values = [f"`{hint}={bool(getattr(ann, hint, None))}`" for hint in _HINTS] if ann else ["none"]
    return " · ".join(values)


def render(tools, resources, templates, prompts) -> str:
    missing = sorted({t.name for t in tools} - set(ERRORS)) + sorted({t.name for t in tools} - set(QUOTA))
    if missing:
        raise SystemExit(
            f"gen_tool_reference: add ERRORS and QUOTA entries for {', '.join(sorted(set(missing)))}"
        )
    lines = [
        "# Tool reference",
        "",
        "<!-- Generated by scripts/gen_tool_reference.py from the running server. Do not edit by hand: run",
        "     `uv run python scripts/gen_tool_reference.py`. CI fails if this file is out of date. -->",
        "",
        f"{len(tools)} tools, {len(resources) + len(templates)} resources and templates, "
        f"{len(prompts)} prompts. "
        "Every tool returns structured content matching its output schema plus a markdown `summary` "
        "(docs/contracts.md B8). Errors come back as `isError=true` with the text "
        "`<CODE>: <message> Next step: <hint>` (B4).",
        "",
        "## Tools",
        "",
        "| Tool | Read-only | Destructive | Searches | Units |",
        "|---|---|---|---|---|",
    ]
    for tool in tools:
        ann = tool.annotations
        search, units = QUOTA[tool.name]
        lines.append(
            f"| [`{tool.name}`](#{tool.name}) | {bool(ann and ann.readOnlyHint)} "
            f"| {bool(ann and ann.destructiveHint)} | {_cell(search)} | {_cell(units)} |"
        )
    for tool in tools:
        search, units = QUOTA[tool.name]
        lines += [
            "",
            f"### {tool.name}",
            "",
            _cell(tool.description),
            "",
            f"**Annotations:** {_annotations(tool)}",
            "",
            "**Inputs**",
            "",
            _params_table(tool.inputSchema),
            "",
            f"**Output:** {_outputs(tool.outputSchema)}",
            "",
            f"**Errors:** {', '.join(f'`{code}`' for code in ERRORS[tool.name])}",
            "",
            f"**Quota estimate (B7):** {search} search calls, {units} units.",
        ]
    lines += ["", "## Resources", "", "| URI | Name | Type | Description |", "|---|---|---|---|"]
    for res in resources:
        lines.append(f"| `{res.uri}` | {res.name} | {res.mimeType or ''} | {_cell(res.description or '')} |")
    for tpl in templates:
        lines.append(
            f"| `{tpl.uriTemplate}` | {tpl.name} | {tpl.mimeType or ''} | {_cell(tpl.description or '')} |"
        )
    lines += ["", "## Prompts", "", "| Prompt | Arguments | Description |", "|---|---|---|"]
    for prompt in prompts:
        args = ", ".join(f"`{a.name}`{'' if a.required else ' (optional)'}" for a in (prompt.arguments or []))
        lines.append(f"| `{prompt.name}` | {args} | {_cell(prompt.description or '')} |")
    return "\n".join(lines) + "\n"


async def collect() -> str:
    from yvi_mcp.config import Settings
    from yvi_mcp.server.app import create_app

    with tempfile.TemporaryDirectory(prefix="yvi-ref-") as tmp:
        settings = Settings(_env_file=None, mode="fixture", data_dir=Path(tmp))
        app = create_app(settings)
        async with create_connected_server_and_client_session(app._mcp_server) as client:
            tools = (await client.list_tools()).tools
            resources = (await client.list_resources()).resources
            templates = (await client.list_resource_templates()).resourceTemplates
            prompts = (await client.list_prompts()).prompts
        app.yvi_context.ledger.conn.close()  # let the temp dir be removed on Windows
    return render(tools, resources, templates, prompts)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--check", action="store_true", help="fail if docs/tool-reference.md is out of date")
    args = parser.parse_args(argv)
    text = anyio.run(collect)
    if args.check:
        current = OUTPUT.read_text(encoding="utf-8").replace("\r\n", "\n") if OUTPUT.exists() else ""
        if current != text:
            print("docs/tool-reference.md is out of date: run uv run python scripts/gen_tool_reference.py")
            return 1
        print("gen_tool_reference: OK")
        return 0
    OUTPUT.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {OUTPUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
