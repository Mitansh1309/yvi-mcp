---
title: MCP basics
type: research
date: 2026-11-19
author: MS
tags: [mcp, protocol, architecture]
requirements: [IR-1, IR-7, IR-8, IR-9, IR-16, IR-19, FR-5.9]
sources: ["https://modelcontextprotocol.io/specification", "https://github.com/modelcontextprotocol/python-sdk"]
---
## Summary
- MCP (Model Context Protocol) is an open protocol that lets an AI application (the **host**, e.g. Claude Desktop) use capabilities exposed by **servers** like YVI-MCP.
- Three roles: the **host** runs the model and the chat; a **client** inside the host keeps one connection per server; the **server** exposes tools, resources and prompts.
- Messages are JSON-RPC 2.0. We use the **stdio** transport only: the host launches our process and talks over stdin/stdout, so nothing else may be printed to stdout (IR-16, IR-19).
- **Tools** are functions the model can call (`tools/list`, `tools/call`). Each has an input JSON Schema, can publish an output schema, and returns structured content plus text (IR-1).
- **Resources** are read-only data addressed by URI (`resources/list`, `resources/read`), e.g. `youtube://video/{id}`.
- **Prompts** are reusable message templates the user can pick (`prompts/list`, `prompts/get`), e.g. `build_playlist`.
- **Elicitation** lets a server ask the user for input or confirmation through the client mid-call. We use it to confirm playlist creation when the client supports it, otherwise a confirmation token (FR-5.9).
- Tool **annotations** (`readOnlyHint`, `destructiveHint`, `idempotentHint`, `openWorldHint`) tell the client how careful to be; only `create_playlist` is destructive (IR-8).

## Key facts
- Session start: `initialize` request → server returns its capabilities and protocol version → `initialized` notification. Capability negotiation decides whether elicitation is available.
- Tool failures that the model can fix (bad input, quota) must come back as a normal result with `isError=true`, not as a JSON-RPC protocol error (IR-9). In the Python SDK this means raising `ToolError`.
- The pinned SDK (`mcp` 1.30.0) reports protocol revision `2025-11-25` via `mcp.types.LATEST_PROTOCOL_VERSION`; this goes into ADR-0007.
- Testing without a real client: the SDK has an in-memory client/server pair, and MCP Inspector (`npx @modelcontextprotocol/inspector`) gives a UI for manual checks.

## Related
[[mcp-python-sdk-v1-vs-v2]] [[0005-stdio-only]]
