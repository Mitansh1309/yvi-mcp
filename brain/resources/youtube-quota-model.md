---
title: YouTube quota model
type: research
date: 2026-11-19
author: PK
tags: [youtube, quota]
requirements: [FR-7, CON-3, AS-6, TBD-9]
sources: ["https://developers.google.com/youtube/v3/determine_quota_cost", "https://developers.google.com/youtube/v3/getting-started#quota"]
---
## Summary
- Every YouTube Data API v3 request costs quota, charged to the Google Cloud project, not to the user.
- Two descriptions of the quota exist. The project brief: one pool of 10,000 units/day where `search.list` costs 100 units. Google's documentation (Nov 2026, quoted in SRS CON-3): `search.list` and `videos.insert` each have their own bucket of 100 calls/day, and every other method shares 10,000 units/day.
- The difference matters a lot: under the brief, 100 searches use the whole day; under the bucket model, searches never touch the 10,000 units.
- We support both in `data/quota.toml` (`model = "buckets"` or `"units"`), defaulting to `buckets`; ADR-0009 records the choice and the Console evidence.
- Failed requests still cost quota, so the ledger charges failures too.
- The daily reset is commonly reported as midnight Pacific Time (AS-6), which is 13:30 IST in November.
- CON-2: one Cloud project only; never create extra projects to get more quota.

## Key facts
| Method | Cost |
|---|---|
| `videos.list`, `channels.list`, `playlistItems.list`, `playlists.list`, `subscriptions.list`, `videoCategories.list` | 1 unit |
| `search.list` | 1 call from the 100/day search bucket (brief: 100 units) |
| `playlists.insert` | 50 units |
| `playlistItems.insert` | 50 units per video |

- A 10-video playlist costs 50 + 50 × 10 = 550 units to create (FR-5.10).
- `quotaExceeded` must never be retried; `rateLimitExceeded` and `backendError` may be (IR-18).

## Related
[[0009-quota-model]] [[oauth-testing-mode]]
