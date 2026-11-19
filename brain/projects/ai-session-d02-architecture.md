---
title: "AI session: Day 2 architecture and server skeleton"
type: ai-session
date: 2026-11-19
author: MS
tags: [ai-session, architecture, mcp, fastmcp]
requirements: [SE-2, IR-7, IR-9, IR-19]
sources: []
---
## Summary
- **Goal:** write the Stage 2 architecture and design documents, the output schemas, and a running FastMCP server with `resolve_input`, using an AI coding assistant (Claude Code) against `docs/contracts.md`.
- **What worked:** giving the assistant the contracts file meant the schemas and tool signatures matched Part B without back-and-forth. Checking the installed SDK's real API (`inspect.signature(FastMCP.tool)`, `create_connected_server_and_client_session`) before coding avoided guessing.
- **What failed first:** the e2e test expected error text to start with `INVALID_INPUT`, but FastMCP 1.30 wraps every exception as `"Error executing tool resolve_input: ..."`. Returning a `CallToolResult` does not help, because FastMCP validates it against the output schema and wraps the failure again.
- **Fix:** a small `YviFastMCP` subclass overrides `call_tool` to unwrap our own `ToolError` and to turn pydantic argument errors into `INVALID_INPUT: <field>: <problem>`. This keeps IR-4/IR-9 exact without patching the SDK.
- **Also found:** the plan's fixture channel id `UCMEDEFAULT00000000000000` is 25 characters (should be 24), and SRS FR-1.2 says "at most 150" candidates while the plan says 160. Both raised at the sync.
- **Review:** every line was read before commit; the stdio test launches the real `serve` command to prove nothing but MCP reaches stdout.

## Key facts
- `mcp` 1.30.0 negotiates protocol revision `2025-11-25` (ADR-0007).
- `ResolveResult.summary` and every other `ToolResult` default `summary=""`, so services can build results and the tool layer fills the markdown.

## Related
[[mcp-basics]] [[mcp-elicitation]] [[0001-language-and-sdk]]
