---
title: Order of liked videos from the YouTube API
type: research
date: 2026-11-27
author: PK
tags: [youtube, likes, tbd-6, live-check]
requirements: [TBD-6, FR-3.1, FR-4]
sources: ["https://developers.google.com/youtube/v3/docs/videos/list", "docs/adr/0006-liked-video-timestamp.md"]
---
## Summary
- `videos.list?myRating=like` returns the user's liked videos **most recently liked first**. This was observed live on Day 6 with the test account (2 units); Google does not document it.
- The response has **no like timestamp**. Each item is the video itself, so the only dates are the video's own (`publishedAt`).
- YVI-MCP therefore uses list order only for "the N most recent likes" (FR-3.1 reads the first 200), and uses `publishedAt` as the time proxy in engagement trends, labelled `timestamp_basis="video_published_at"` (ADR-0006).

## Key facts
- Clicking 👍 on an already-liked video **removes** the like. A live order check must use videos the account has not liked before.
- A removed or unavailable video cannot be liked and does not appear in the list.
- The response is cached for 15 minutes like any per-user read; a re-check must bypass the cache (`fresh=True`) or it will show the old order and cost 0 units.

## Related
[[0006-liked-video-timestamp]] [[youtube-api-methods]] [[cache-policy]]
