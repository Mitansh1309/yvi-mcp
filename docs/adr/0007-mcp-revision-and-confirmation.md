# ADR-0007: MCP revision and the confirmation mechanism

## Status

Accepted, 2026-11-19. Resolves TBD-7.

## Context

The SRS targets "the latest revision the pinned SDK supports" (TBD-7) and requires that a playlist is created only
after the user explicitly confirms (FR-5.7 to FR-5.9, NFR-SAFE-2). MCP offers **elicitation**: during a tool call
the server can ask the client to show the user a form and return the answer. Not every client implements it
(AS-2), so the server cannot rely on it alone. The AI model itself can also be manipulated by text inside video
metadata (NFR-SEC-4), so a confirmation must not be something the model can produce on its own.

## Decision

- **Protocol revision:** whatever the pinned SDK negotiates. `uv run python -c "import mcp.types as t;
  print(t.LATEST_PROTOCOL_VERSION)"` prints **`2025-11-25`** with `mcp` 1.30.0.
- **Two-path confirmation in `create_playlist`:**
  1. If the client declared the elicitation capability, the server calls `ctx.elicit()` with the plan summary and a
     `ConfirmForm` (`confirm: bool`, `privacy_status`, `title`). Anything but *accept* with `confirm=true` cancels
     the plan and returns `CONFIRMATION_REQUIRED` ("User declined").
  2. Otherwise `plan_playlist` returns a **single-use confirmation token**, bound to a hash of the plan, valid for
     15 minutes. `create_playlist` must be called with that exact token.
- `create_playlist` is the only tool annotated `destructiveHint=true, readOnlyHint=false`, so clients that ask
  before destructive calls will prompt the user too.

## Consequences

- With elicitation the user confirms in the client's own UI, outside the model's control.
- Without it, the token proves `plan_playlist` ran and the preview was shown; the tool description and the
  `video-to-playlist` skill tell the model to wait for an explicit "yes". This is weaker, which is why the token is
  single-use, short-lived and bound to the exact plan content.
- Tests cover both paths: an in-memory client with an `elicitation_callback` (accept and decline) and the token flow
  (missing, wrong, expired, reused).
- `create_playlist` is the only async tool, because elicitation awaits the client.

## Brain sources

[[mcp-elicitation]] [[mcp-basics]]
