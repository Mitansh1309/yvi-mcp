---
title: Live verification (Day 10)
type: review
date: 2026-12-04
author: PK
tags: [review, live, performance, oauth, quota]
requirements: [NFR-PERF-2, NFR-PERF-3, FR-5, FR-6.2, FR-6.5, CON-5, CON-6, NFR-QUAL-6]
sources: ["docs/test-report-live.md", "scripts/live_smoke.py", "docs/defect-log.md"]
---

## Summary

Day 10 ran the product against the real YouTube API from a team member's account. Three tools pass their live
targets; `find_similar_channels` and `recommend_videos` work but take 13–15 s cold against a 10 s target. A private
playlist was created after incremental write consent, checked on youtube.com and deleted, and logout left no personal
data in the cache.

## What we learned

- **Live latency is round trips, not computation.** A fully cached run of the slow tools takes under 0.5 s. Cold,
  each makes 30–40 YouTube requests one after another at 0.2–0.6 s each. Fixture tests and local perf tests
  (NFR-PERF-4) cannot show this; only a live cold run does. The fix is parallel reads, which first needs the per-call
  quota attribution (`current_call`) to follow the work into worker threads.
- **Errors are not cached, so a request that always fails costs every time.** Channels reporting 0 videos answered
  404 for their uploads on every call: 13 units and about 4.7 s per call. Asking only when there is something to
  fetch fixed it (defect 21). Check `statistics` before asking for content.
- **Testing-mode sign-ins really do expire after 7 days (CON-5).** Day 10 started with an expired token;
  `auth login` restored it without touching the cache or the ledger.
- **In-tool consent depends on the browser coming to the front.** Inside an MCP client the server cannot print the
  sign-in link, because stdout carries the protocol. When nobody answered within 120 s, the server returned
  `INSUFFICIENT_SCOPE` with the `auth login --write` hint, which worked. Writing the link to the server log would make
  the in-tool path easier to recover from.
- **The perf plan and the day budget conflict.** Three cold runs of the four heavy tools cost up to 42 searches;
  the Day 10 budget is 30. The budget guard refused `plan_playlist` in two runs instead of overspending.

## Numbers

| Tool | Cold p95 (3 runs) | Target |
|---|---|---|
| `find_similar_videos` | 3.0 s | 10 s |
| `find_similar_channels` | 14.9 s | 10 s |
| `recommend_videos` | 14.3 s | 10 s |
| `plan_playlist` | 2.9 s (1 run) | 10 s |
| `analyse_engagement` | 10.3 s fully cold | 15 s |

Write test: 17 of 17 videos inserted, private, 17.8 s, 900 units. Quota today: 42 searches, 1,256 units.

## Related

- [[failure-modes]]: how each platform failure reaches the user; the live run hit two of them (expired sign-in,
  missing write scope)
- [[live-test-policy]]: the budget and account rules these runs followed
- [[stage-3-review]]: the testing stage this closes out
