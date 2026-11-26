---
title: Connecting MCP clients to YVI-MCP
type: howto
date: 2026-11-21
author: MS
tags: [mcp, clients, claude-desktop, inspector, setup]
requirements: [NFR-QUAL-5, NFR-QUAL-6, IR-7, IR-16, TBD-8]
sources: ["https://modelcontextprotocol.io/docs/tools/inspector", "README.md"]
---
## Summary
- Every client launches the server itself over **stdio** with `uv --directory <repo> run yvi-mcp serve`; nothing listens on a port (ADR-0005).
- **Fixture mode** (`YVI_MODE=fixture`) needs no credentials, so anyone on the team can connect a client on day one; `YVI_READ_ONLY=false` is only needed once playlist creation exists (Day 6).
- **MCP Inspector:** `npx @modelcontextprotocol/inspector -e YVI_MODE=fixture -- uv --directory <repo> run yvi-mcp serve`, then Connect → Tools. Best for checking schemas, annotations and structured content.
- **Claude Desktop:** add an `mcpServers.yvi-mcp` entry to `claude_desktop_config.json` (`%APPDATA%\Claude\` on Windows) and restart. On Windows `command` must be the full path to `uv.exe` and every backslash doubled.
- **Claude Code:** `claude mcp add yvi-mcp -e YVI_MODE=fixture -- uv --directory <repo> run yvi-mcp serve`.
- If a client cannot connect, something probably wrote to stdout: run `uv run yvi-mcp serve` alone and check that nothing appears (IR-19), then read the client's MCP log.

## Key facts
- Good first prompts in fixture mode: "Get details for LA000000001", "What's on @la_channel1?", "Search for linear algebra videos under 20 minutes", "How much quota have I used?".
- Live mode adds `YVI_API_KEY` and `YVI_CLIENT_SECRETS` to the `env` block (or a `.env` in the repo, which the server reads from its working directory).

## Related
[[mcp-basics]] [[0008-interop-clients]] [[0005-stdio-only]]
