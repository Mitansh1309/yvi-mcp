---
title: Failure modes and how each one reaches the user (Day 9)
type: research
date: 2026-11-30
author: PK
tags: [errors, reliability, quota, testing]
requirements: [TQ-4, IR-4, IR-18, FR-6.3, FR-7.5, NFR-QUAL-3, FR-5.13]
sources: ["https://developers.google.com/youtube/v3/docs/errors", "docs/defect-log.md"]
---

## Summary

- Every platform failure is tested through the real tools in `tests/integration/test_negative_platform.py`:
  quota exhausted mid-tool, rate limiting, server errors, expired sign-in, no YouTube channel and bad IDs.
- Faults are injected into the simulated API with `FixtureTransport(fail={"search.list": "quotaExceeded"})`.
  The rule format is `reason[:times][@field=value]`, so `backendError@myRating=like` breaks only the liked-videos
  read, and `rateLimitExceeded:2` fails twice and then answers.
- Retries live only in `LiveTransport` (IR-18: at most 3, exponential backoff with jitter, never for
  `quotaExceeded`). Fixture mode has no retry layer, so retry cases run the real live transport over the
  simulated API through `httpx.MockTransport`, with `sleep` replaced so no time passes.
- **Defect found (#16 in the defect log).** After YouTube answered `quotaExceeded`, the next search tool was
  refused by the budget guard with `QUOTA_BUDGET_INSUFFICIENT` and the hint "raise YVI_BUDGET_* in .env". A
  bigger local budget cannot help once YouTube itself has run out. The guard now answers `QUOTA_EXCEEDED` with
  the reset time and the quota hint whenever a needed bucket is marked exhausted (FR-7.5). It still fails fast:
  nothing is sent.
- Personal-data features degrade rather than fail (NFR-QUAL-3): when likes, subscriptions, playlists or playlist
  items fail, `recommend_videos` and `analyse_engagement` return results from the other sources plus a warning
  naming the missing one. Quota exhaustion is deliberately *not* treated as partial, because every later read
  would fail too.
- The IR-4 hint audit (`tests/unit/test_error_hints.py`) resolves every `YviError(...)` hint statically, and
  follows pass-through helpers (`_refused_create(..., hint)`) to their callers in the same file. The three hints
  built at run time (API error map, budget hint, planner binding constraint) are listed in `DYNAMIC` and checked
  by their own tests, so a new computed hint must be added there deliberately.

## Key facts

| Failure | Code the user sees | Requests sent | Test |
|---|---|---|---|
| `quotaExceeded` on the 2nd call of `find_similar_videos` | `QUOTA_EXCEEDED`, bucket marked exhausted | 2, then 0 for later searches | `test_quota_exceeded_mid_tool_marks_the_bucket_and_later_searches_fail_fast` |
| `rateLimitExceeded` x4 / x2 | `RATE_LIMITED` / success | 4 / 3 | `test_rate_limited_four_times_gives_rate_limited`, `test_rate_limited_twice_then_succeeds` |
| `backendError` x4 | `UPSTREAM_ERROR` | 4 | `test_backend_error_four_times_gives_upstream_error` |
| `YVI_FIXTURE_AUTH=expired` | `AUTH_REQUIRED` for personal tools; public tools work | 0 for the refused call | `test_expired_sign_in_blocks_personal_tools_only` |
| `youtubeSignupRequired` on create | `CHANNEL_REQUIRED`; the plan stays valid | 1 (`playlists.insert`) | `test_create_without_a_youtube_channel_is_channel_required` |
| Malformed ID | `INVALID_INPUT` naming `ref` | 0 | `test_invalid_id_is_invalid_input_with_no_request` |
| One personal source down | results plus a warning | the other sources | `tests/integration/test_reliability.py` |

## Related

- [[youtube-error-reasons]]: the YouTube reasons and the codes they map to
- [[youtube-quota-model]]: buckets, costs and the reset time
- [[ai-session-d03-retry-backoff]]: why the retry policy looks the way it does
- [[security-review]]: the Day 8 suite these tests sit next to [[0011-transport-chain]]
