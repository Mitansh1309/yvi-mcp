---
title: YouTube engagement analytics
type: research
date: 2026-11-29
author: SS
tags: [fr-4, engagement, analytics, quota]
requirements: [FR-4.1, FR-4.2, FR-4.3, FR-4.4, FR-4.5, FR-4.6, FR-4.7, AS-5, NFR-PERF-6, NFR-QUAL-3]
sources: ["../../docs/contracts.md", "../../docs/srs/SRS_YVI-MCP_v1.0.docx"]
---

## Summary

- Count liked videos and saved playlist entries as activity. An entry can contribute to both sources when the user liked and saved the same video. Fetch metadata once per video ID.
- Use named YouTube categories and count each topic once per video observation. Channel shares and category percentages use the respective classified observations as their denominators.
- Group timestamps by UTC month or ISO week. Likes use video publication dates as a proxy. Subscriptions use the subscription date, and playlist items use the date added.
- Count durations in the six specified buckets. A video exactly 60 seconds long counts toward Shorts share, and a video exactly 60 minutes long belongs to the 40–60 minute bucket.
- Compare two inclusive date ranges. Report period B minus period A for activity volume, category percentage points, and median duration. Display absolute top-channel counts for each period.

## Sampling and quota

Use the FR-3 source caps and enrich at most 1,000 distinct video IDs. Missing video metadata may still leave a dated playlist entry for trends and volume. The sample sizes report source records read and observations with video metadata separately.

A full fixture sample used zero searches and 50 other quota units. The analysis uses the existing cache and ledger, with no separate persistence for engagement data.

## Related

[[fr3-recommendations]] [[0006-liked-video-timestamp]] [[synthetic-corpus-design]]
