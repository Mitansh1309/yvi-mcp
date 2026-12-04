---
title: FR-5 plan lifecycle, states and confirmation tokens
type: howto
date: 2026-11-23
author: SH
tags: [playlists, planner, plan-store, tokens, fr-5]
requirements: [FR-5.1, FR-5.2, FR-5.5, FR-5.6, FR-5.7, IR-3]
sources: ["src/yvi_mcp/services/plan_store.py", "src/yvi_mcp/services/playlist_planner.py", "tests/integration/test_planner.py"]
---

## Summary

- `plan_playlist` merges the request with structured inputs (structured wins), gathers, filters, scores and
  selects videos, orders them by relevance, and returns a preview with one pass/fail check per constraint.
- A feasible plan is stored in the in-memory `PlanStore` and returned with `plan_id`, a single-use
  `confirmation_token` and `expires_at` (now + `plan_ttl_minutes`, default 15).
- The preview's `estimated_creation_cost` is `50 + 50·n` units: one playlist insert plus one item insert per video.
- An infeasible plan raises `CONSTRAINTS_UNSATISFIABLE` and nothing is stored.

## Key facts

- States: `planned`, `confirmed`, `creating`, `created`, `partially_created`, `failed`, `cancelled`, `expired`.
  A `planned` plan past `expires_at` becomes `expired` the next time it is read.
- The token is bound to `sha256` of the canonical JSON `[video ids, title, privacy]`; if the items change, the
  token stops working.
- `validate(plan_id, token)` raises `CONFIRMATION_REQUIRED` (hint "call plan_playlist again") when the plan is
  missing, the token does not match or was used, the plan expired, was cancelled or is past `confirmed`, or the
  hash no longer matches.
- `mark_used` spends the token at the first write attempt; `store_result` and `result_for` keep the create
  result per token for idempotent replay (FR-5.12, Day 6).
- Checks: `total_duration`, `max_video_minutes`, `min_video_minutes`, `language`, `max_videos`, `no_duplicates`.
  An unset limit passes with "no limit" or "any language".
- Binding constraint: the best achievable total is the longest set ≤ the target within `max_videos`. Then
  relax language, then max video length, one at a time, over the already gathered candidates (no new searches).
  The first one that makes a plan fit is named; otherwise "not enough matching videos".
- Message: "Best achievable total is H:MM:SS with N videos; binding constraint: <name>", with a hint per name.

## Related

[[fr5-selection-algorithm]] [[fr5-constraint-grammar]] [[0007-mcp-revision-and-confirmation]]
