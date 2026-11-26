---
title: Writing MCP tool descriptions for LLM clients
type: howto
date: 2026-11-26
author: MS
tags: [mcp, tools, prompts, resources, llm-clients]
requirements: [IR-1, IR-2, IR-7, IR-8, NFR-QUAL-8, FR-1, FR-6.4]
sources: ["https://modelcontextprotocol.io/docs/concepts/tools", "docs/contracts.md"]
---
## Summary
- The client model picks a tool from its **name, description and input schema only**, so the description must say what the tool returns, what it costs and when *not* to use it, in one or two sentences.
- **State the cost** in every description ("Costs up to 3 search calls and 10 units", "Costs no quota"). This lets the model prefer cheap tools and explain quota use to the user (FR-7).
- **State the ranking basis** where users may ask about it: `find_similar_videos` says it ranks by topic, title, tags, category, language, length and recency, "never by views or likes" (NFR-QUAL-8), and that every result says why it matched.
- **Put limits in the schema, not the prose**: `Field(ge=1, le=50)`, `max_length`, `Literal[...]`. The SDK publishes them as JSON Schema, and our `YviFastMCP` turns violations into `INVALID_INPUT: <field>: <reason>`.
- **Give every parameter a short `description`** with an example (`"ISO date, e.g. 2025-01-31"`, `"Language name or 2-letter code, e.g. Hindi or hi"`); models copy the example format.
- **Annotations** (IR-8): reads are `readOnlyHint=True, idempotentHint=True`; `get_quota_status` and `auth_status` set `openWorldHint=False` because they never touch YouTube. Only `create_playlist` is destructive.
- **Summaries** (IR-2): start with the YouTube attribution, then a table with links; warnings go in `> ⚠` lines. `auth_status` has no attribution line because it shows no YouTube data, and it is built only from `AuthStatus` fields, which hold no tokens.
- **Resources** (IR-7) are JSON views for clients that browse rather than call: `youtube://video/{video_id}`, `youtube://channel/{channel_id}`, `yvi://quota/status`. Each read reuses the matching tool's lifecycle (estimate, guard, cache, ledger, log), and errors arrive as the same `CODE: message Next step: hint` text.
- **Prompts** (IR-7) are user-message templates. `build_playlist` lists the five constraints to confirm and says not to call `create_playlist` before a clear yes; `explain_similarity` asks the model to explain the `reasons` column.

## Key facts
- Prompt arguments arrive as strings from clients; FastMCP validates and converts them with the function's type hints (e.g. `hours: float`).
- FastMCP wraps resource-function errors as "Error creating resource from template: …"; `YviFastMCP.read_resource` unwraps them so the client sees our B4 text.

## Related
[[mcp-basics]] [[client-setup]] [[runner-lifecycle]] [[fr1-similarity]]
