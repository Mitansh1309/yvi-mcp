# ADR-0008: Clients used for interoperability testing

## Status

Accepted, 2026-11-19. Confirmed with one amendment on Day 10 (2026-12-04), which closes TBD-8: all three clients
ran the server live against the real API, and every FR is demonstrated from at least two of them
([interop report](../interop-report.md)).

## Context

NFR-QUAL-5 requires every functional requirement to be demonstrable from at least two MCP clients (TBD-8). The
clients must run the server locally over stdio (ADR-0005), be available to all four members on Windows and macOS,
and be usable in the Stage 4 live demo.

## Decision

- **Claude Desktop**: the primary end-user client and the main demo client. Supports tools and skills; used for
  skill evaluations. Amended on Day 10: the Windows build tested (18.35363.0) offers no MCP resources or prompts in
  its UI, so resources and prompts are demonstrated in the other two clients.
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

### Day 10 result

- The Inspector (2.13.0) and Claude Code (2.1.336) both negotiated protocol version 2025-11-25 with the server.
- In the Inspector and Claude Code, 12 of the 13 tools ran live; `create_playlist` cannot complete there (see
  below) and was verified live through the confirmation token. Claude Desktop ran the tools of its scenarios.
  Resources and prompts work in the Inspector and Claude Code (see the amendment above).
- Elicitation differs as expected: headless Claude Code advertises it but cannot show it, so the server treats the
  missing answer as a no and cancels the plan. Creation with the confirmation token was verified live, so the token
  fallback is what keeps such clients working.
- One server fix came out of it: `serverInfo.version` now reports yvi-mcp's version instead of the MCP SDK's.

## Brain sources

[[mcp-basics]], [[interop-findings]]
