---
title: Live API test policy and budget
type: howto
date: 2026-11-29
author: PK
tags: [testing, quota, ci, live]
requirements: [TQ-5, NFR-BR-2, NFR-QUAL-7, IR-10, CON-1]
sources: ["https://developers.google.com/youtube/v3/determine_quota_cost", "https://docs.github.com/actions/using-workflows/events-that-trigger-workflows#schedule"]
---

## Summary

- Daily development runs in fixture mode. The real API is touched only by the live tests, the manual
  `scripts/live_smoke.py`, and the planned live checks in Appendix D4 of the build plan.
- `tests/live/` holds the live tests. Each is marked `@pytest.mark.live`, the default `pytest` run leaves them
  out (`-m 'not live'`), and they are skipped when `YVI_API_KEY` is not set.
- One live run uses at most **5 searches and 500 units** (NFR-BR-2). All tests in a run share one AppContext,
  so the quota guard enforces this before each request. A run in practice: 4 searches and about 20 units.
- `.github/workflows/live.yml` runs `uv run pytest -m live` every Monday at 03:00 UTC and on manual dispatch
  (`gh workflow run live.yml`). It needs the repository secret `YVI_API_KEY` and fails early if it is missing.
- The live server is read-only: live tests never write to YouTube.
- Shape parity (`tests/live/test_shape_parity.py`) fetches one video and one channel from both the real API and
  the fixture through the same provider calls. It checks that every key `video_from_json` and `channel_from_json`
  read is present in both, with the same JSON type. A key-free half runs on every PR to catch fixture drift.
- Observability (`tests/integration/test_observability.py`) runs one call of every tool in fixture mode and parses
  the JSON log: each `tool_call` line has `tool`, `call_id`, `duration_ms`, `cache_hit`, `quota_units`,
  `quota_search`, and `error_code` when the call failed (NFR-QUAL-7).

## Key facts

| When | Who | Budget |
|---|---|---|
| Daily development | everyone | fixture mode; ad-hoc live use 5 searches and 200 units per person per day (`YVI_BUDGET_*` in `.env`) |
| `live.yml` (weekly and manual) | CI | 5 searches, 500 units per run |
| Day 10 live verification and interop | PK, MS | 30 searches, 3,000 units in total |
| Day 11 rehearsal and Stage 4 demo | all | 20 searches, 2,000 units each |

- The quota resets at midnight Pacific time (13:30 IST in November). If it runs out, switch to fixture mode.
- Do not run `live.yml` twice in a row by hand: both runs draw on the same daily project quota. The workflow's
  concurrency group stops two runs from overlapping.
- `scripts/live_smoke.py --perf` repeats each read tool 3 times and prints p50/p95. After the first call the rest
  come from the cache, which is the real hot path. It is used on Day 10.
- Without `--oauth` the script uses a temporary data dir (no cache); with `--oauth` it uses your sign-in and data dir.
- Pytest gotcha: `item.keywords` includes the directory name, so a `"live" in item.keywords` check also skips
  non-live tests under `tests/live/`. Check `item.get_closest_marker("live")` instead.

## Related

[[cache-policy]] [[oauth-testing-mode]] [[fixture-transport]] [[runner-lifecycle]] [[0009-quota-model]]
