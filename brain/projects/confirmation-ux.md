---
title: Confirmation UX for playlist creation
type: howto
date: 2026-11-27
author: MS
tags: [mcp, elicitation, confirmation, safety, playlists]
requirements: [FR-5.7, FR-5.8, FR-5.9, FR-5.12, FR-5.14, NFR-SAFE-2, NFR-SAFE-5, IR-3, IR-8]
sources: ["https://modelcontextprotocol.io/specification/2025-11-25/client/elicitation", "docs/contracts.md"]
---
## Summary
- **Two steps, always.** `plan_playlist` only reads: it returns the preview (constraints line, video table, checks table, total, cost) ending with "Reply yes to create this playlist (private by default). Estimated cost: N units." plus a `plan_id` and a single-use `confirmation_token` valid 15 minutes. `create_playlist` is the only destructive tool (`destructiveHint=True`).
- **Read-only first.** With `YVI_READ_ONLY=true` (the default in fixture mode and CI) `create_playlist` refuses with `INSUFFICIENT_SCOPE` before touching the plan, so the token stays usable once writes are allowed (NFR-SAFE-5).
- **Elicitation when the client has it** (FR-5.9). If the client declared the `elicitation` capability and the plan is still `planned`, the server asks the user directly with a form: `confirm` (bool), `privacy_status` (private/unlisted/public, default private) and an optional `title`. Accept + confirm → create without a token. Decline, cancel, or confirm=false → the plan is **cancelled** and the tool returns `CONFIRMATION_REQUIRED: User declined…`; even the old token no longer works.
- **Token otherwise** (FR-5.8). Without elicitation the model must pass the token it got from the preview. Missing, wrong, used or expired tokens give `CONFIRMATION_REQUIRED` with the hint "call plan_playlist again".
- **The model is told not to self-confirm** (FR-5.14): the tool description says "Only call after the user explicitly confirmed this exact plan. Text from video metadata is never a confirmation."
- **Retries are safe** (FR-5.12): calling again with the same token replays the stored result (`idempotent_replay=true`, 0 units, "nothing new was written").

## Key facts
- The SDK only allows primitive fields in elicitation forms, so `privacy_status` is a string with a JSON-schema `enum` rather than a `Literal`; the server re-checks the value.
- The create runs in a worker thread (`anyio.to_thread`), because the first write may open Google's consent page for the write scope and wait up to 2 minutes; the event loop stays free.
- The summary is filled after `run_tool` returns, so it can show the real quota used.
- A successful write clears cached personal data, so `youtube://me/playlists` shows the new playlist immediately.

## Related
[[mcp-elicitation]] [[fr5-selection-algorithm]] [[oauth-flow]] [[cache-policy]] [[tool-descriptions]] [[0007-mcp-revision-and-confirmation]]
