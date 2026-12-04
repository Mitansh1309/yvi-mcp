---
title: MCP Python SDK v1 vs v2 (why we pin v1)
type: decision
date: 2026-11-19
author: MS
tags: [mcp, python, sdk, dependencies]
requirements: [TBD-1, TBD-7, DEP-2, NFR-SEC-7]
sources: ["https://github.com/modelcontextprotocol/python-sdk", "https://pypi.org/project/mcp/"]
---
## Summary
- The official Python SDK is the `mcp` package. The **v1 line** (1.x) provides the high-level `FastMCP` API: decorate functions with `@mcp.tool()`, `@mcp.resource()`, `@mcp.prompt()`.
- **v2** (2.x) has been stable since mid-2026 but is a major rework, so v1 code and examples do not carry over unchanged.
- Most AI coding assistants, tutorials and client examples still target the v1 `FastMCP` API, which matters because the team builds with AI assistants under a tight 11-day schedule.
- v1 is still being released, so we are not on an abandoned line.
- Decision: pin `mcp[cli]>=1.27,<2` in `pyproject.toml`; `uv.lock` fixes the exact version (1.30.0 on Day 1). Migration to v2 is future work.
- The upper bound `<2` protects us from an accidental major upgrade; the D7 troubleshooting entry covers `ImportError: cannot import name 'FastMCP'` if 2.x ever gets installed.

## Key facts
- Installed on Day 1: `mcp` 1.30.0, protocol revision `2025-11-25`.
- `FastMCP` derives a tool's input schema from type hints and, when the return type is a pydantic model, publishes an output schema and structured content, which gives us IR-1 almost for free.
- `mcp.shared.memory.create_connected_server_and_client_session` gives in-memory end-to-end tests without spawning a process (TQ-3).
- Recorded formally in ADR-0001 (language and SDK) and ADR-0007 (protocol revision and confirmation), both on Day 2.

## Related
[[mcp-basics]] [[0001-language-and-sdk]]
