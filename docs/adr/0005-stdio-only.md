# ADR-0005: stdio transport only in release 1.0

## Status

Accepted, 2026-11-19. Resolves TBD-5.

## Context

MCP servers can talk to clients over stdio (the client launches the server as a child process) or over Streamable
HTTP. IR-16 allows HTTP as an option, but only bound to 127.0.0.1 with a per-session secret. The deployment model is
single-user and local (SRS 2.4), and every client we target (Claude Desktop, Claude Code, MCP Inspector) launches
local servers over stdio.

## Decision

Release 1.0 offers **stdio only**: `yvi-mcp serve` runs `FastMCP.run(transport="stdio")`. No network listener is
opened. Streamable HTTP is out of scope for 1.0.

## Consequences

- No port, no session secret, no exposure to other processes on the network: a smaller attack surface (NFR-SEC).
- stdout is reserved for MCP messages. All logging goes to stderr or a file (IR-19), enforced by
  `tests/e2e/test_server_boot.py`, which launches `serve` as a real subprocess and initialises over stdio.
- One server process per client session; state such as pending playlist plans lives in that process.
- Adding HTTP later means a new ADR, the localhost binding and secret from IR-16, and auth on every request.

## Brain sources

[[mcp-basics]]
