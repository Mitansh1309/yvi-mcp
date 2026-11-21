---
title: FR-5 playlist selection algorithm
type: howto
date: 2026-11-21
author: SH
tags: [playlists, planner, knapsack, fr-5]
requirements: [FR-5.3, FR-5.4, FR-5.5, NFR-PERF-4]
sources: ["src/yvi_mcp/services/playlist_planner.py", "tests/unit/test_selection.py"]
---

## Summary

- The planner gathers candidates with at most 5 searches, filters them, scores relevance, then picks a set whose
  total duration fits the target window.
- q1 = topic and q2 = topic with a duration bucket (≤4 min short, ≤20 min medium) ask for 25 results each (page 1);
  q3 = the top 3 terms of the q1 results that are not already in the topic.
- q4 and q5 repeat q1 and q2 with 50 results and keep ranks 26–50, which is page 2, because the provider's
  `search()` has no page token. They run only while the usable candidate duration is under twice the target.
- Every excluded video is counted once, under the first filter it fails: not_public, live_or_upcoming, no_duration,
  too_long, too_short, unknown_language, wrong_language, duplicate.
- Relevance is `0.7·cos(query, video) + 0.3·(1 − rank/len(results))`, with weights from `weights.toml`; the IDF
  corpus is the topic (plus seed) and the candidates.
- `select()` is a 0/1 knapsack in numpy over 10-second units, maximising total relevance with the total inside
  `[T·(1−tol), T]`.

## Key facts

- Durations are rounded up to whole 10-second units; the exact total in seconds is re-checked before a set is
  returned. Rounding adds under one unit per video, so the table allows `upper // 10 + max_items` units, which
  keeps sets like 299 s + 301 s = 600 s reachable.
- The table keeps the best value for every (item count, exact unit total), so both the lower bound of the window
  and `max_items` are enforced directly. Dropping the lowest-relevance item and re-running can miss a valid
  smaller set (540 s + 60 s with max 1 and window 540–600 s).
- Unknown-language videos are excluded unless `allow_unknown_language`, even when no language is requested.
- Items are sorted by video id first, so equal relevance always gives the same set whatever the input order.
- Hard cap: the upper bound may not exceed 36,000 s (600 minutes).
- 200 items for a 600-minute target select in well under 500 ms (NFR-PERF-4).
- Property tests compare `select()` with a brute-force optimum on 200 random sets of up to 12 videos.

## Related

[[fr5-constraint-grammar]] [[tfidf-cosine]]
