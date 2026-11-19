---
title: MCP elicitation
type: research
date: 2026-11-19
author: MS
tags: [mcp, elicitation, confirmation, safety]
requirements: [FR-5.7, FR-5.8, FR-5.9, NFR-SAFE-2, NFR-SEC-4, AS-2]
sources: ["https://modelcontextprotocol.io/specification/2025-11-25/client/elicitation", "https://github.com/modelcontextprotocol/python-sdk"]
---
## Summary
- **Elicitation** lets a server, in the middle of a tool call, ask the client to collect input from the user. The server sends a message and a flat JSON Schema (strings, numbers, booleans, enums); the client shows a form.
- The user's answer comes back with an **action**: `accept` (with the data), `decline` or `cancel`. Only `accept` carries content.
- A client must declare the `elicitation` capability during `initialize`; the server should check it before asking. Clients that do not support it simply cannot be asked.
- In FastMCP v1 a tool asks with `await ctx.elicit(message=..., schema=SomePydanticModel)`, which makes the tool async.
- For YVI-MCP this is the strongest confirmation for `create_playlist`: the user answers in the client's UI, not through the model, so text injected into video descriptions cannot fake a "yes" (NFR-SEC-4).
- Because support is not guaranteed (AS-2), we also issue a **single-use confirmation token** from `plan_playlist` and require it when elicitation is unavailable (FR-5.9). ADR-0007 records the decision.

## Key facts
- Our form: `ConfirmForm(confirm: bool, privacy_status: "private" | "unlisted" | "public" = "private", title: str)`.
- Decline or cancel → cancel the plan and return `CONFIRMATION_REQUIRED` ("User declined").
- Servers must not use elicitation to ask for passwords or other secrets.
- Tests use `create_connected_server_and_client_session(..., elicitation_callback=...)` to simulate accept and decline without a real client.

## Related
[[mcp-basics]] [[0007-mcp-revision-and-confirmation]]
