# ADR-0008: Clients used for interoperability testing

## Status

Accepted, 2026-11-19. Partially resolves TBD-8; the Day 10 interop report confirms or amends it.

## Context

NFR-QUAL-5 requires every functional requirement to be demonstrable from at least two MCP clients (TBD-8). The
clients must run the server locally over stdio (ADR-0005), be available to all four members on Windows and macOS,
and be usable in the Stage 4 live demo.

## Decision

- **Claude Desktop**: the primary end-user client and the main demo client. Supports tools, resources and
  prompts; used for skill evaluations.
- **MCP Inspector** (`npx @modelcontextprotocol/inspector`): the developer client. Shows raw schemas,
  annotations and structured content, so it is the reference for "does the protocol output look right".
- **Claude Code**: a third client, also how most of the team runs AI-assisted development; it verifies the server
  works in a second LLM host.
- Connection configs for all three are in the README (fixture mode needs no credentials).

## Consequences

- Day 10 runs every FR on all three clients and records a pass/fail matrix in `docs/interop-report.md`, together
  with the negotiated protocol version from the Inspector.
- If a client cannot handle a schema feature, the fix goes into the server with a test, not a client-specific branch.
- Elicitation support differs between clients; the token fallback (ADR-0007) keeps `create_playlist` usable on all.

## Brain sources

[[mcp-basics]]
