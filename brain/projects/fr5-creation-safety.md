---
title: FR-5 playlist creation safety rules
type: howto
date: 2026-11-27
author: SH
tags: [playlists, creator, safety, quota, fr-5]
requirements: [FR-5.8, FR-5.10, FR-5.11, FR-5.12, FR-5.13, NFR-SAFE-1, NFR-SAFE-3]
sources: ["src/yvi_mcp/services/playlist_creator.py", "tests/integration/test_playlist_creator.py"]
---

## Summary

- `services/playlist_creator.py` is the only module that calls `insert_playlist` and `insert_playlist_item`
  (NFR-SAFE-1). Outside `providers/`, a grep for those names finds only this module and the fixture
  transport's simulated API handler.
- `create(ctx, plan_id, *, confirmation_token, elicitation_confirmed, privacy_status="private", title=None)`
  writes a confirmed plan as a playlist, private by default (FR-5.11, NFR-SAFE-3).

## Key facts

- Order of steps: confirmation → quota pre-check (`50 + 50·n` units) → write scope → mark token used → insert
  the playlist → insert items in plan order → store the result. Nothing is written before the first three pass.
- Without elicitation, `plan_store.validate(plan_id, token)` must pass, else `CONFIRMATION_REQUIRED` (FR-5.8).
  With elicitation the plan must still be live and unchanged; it is checked with its own token.
- A failed quota pre-check or missing write scope leaves the plan `planned` and the token unused (FR-5.10).
- `CHANNEL_REQUIRED` from `insert_playlist` puts the plan back to `planned` and un-marks the token (FR-5.13).
  Any other `insert_playlist` error sets the plan to `failed`.
- An item insert that fails goes into `failed` and the loop continues, giving `partially_created`. Auth, scope,
  quota and rate-limit errors stop the run instead, because every later insert would fail the same way.
- Same token after a result is stored: the stored result comes back with `idempotent_replay=True` and nothing
  is written (FR-5.12).
- One call at a time per plan: `create` runs inside `plan_store.exclusive(plan_id)`, a lock-guarded section that
  also covers the confirmation check. Tool calls run in worker threads, and the write-scope sign-in can take
  minutes live, so without it two calls with the same token both passed `validate` and wrote two playlists.
  The second call is refused at once (`CONFIRMATION_REQUIRED`, "already being created"); retrying with the same
  token after the first finishes replays its result (PR #32 review).
- A replay costs nothing, so the tool marks it (`replay=True`) and the estimator gives 0 units. Without this the
  runner's quota pre-check refused a retry with `QUOTA_BUDGET_INSUFFICIENT` when quota had run out (PR #32 review).
- Resume: if the plan has a `playlist_id` but no stored result, the next call lists the playlist with cache
  reads skipped (a stale cached list would cause duplicate inserts) and inserts only the missing videos, at
  positions that keep plan order.
- Title: user title, else the plan's title, else `"<Topic> – <H>h<MM>m (YVI)"` for the target, cut to 150 chars.
  Description: `"Created by YVI-MCP on <date>. Constraints: <...>. Selected from YouTube metadata."`

## Related

[[fr5-plan-lifecycle]] [[fr5-selection-algorithm]] [[0007-mcp-revision-and-confirmation]] [[0009-quota-model]]
