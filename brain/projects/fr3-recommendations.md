---
title: Personalized video recommendations
type: research
date: 2026-11-27
author: SS
tags: [fr-3, recommendations, tfidf, quota]
requirements: [FR-3.1, FR-3.2, FR-3.3, FR-3.4, FR-3.5, FR-3.6, FR-3.7, FR-3.8, NFR-PERF-6, NFR-QUAL-3, NFR-QUAL-8]
sources: ["../../docs/contracts.md", "../../docs/srs/SRS_YVI-MCP_v1.0.docx"]
---

## Summary

- Build a weighted TF-IDF profile from likes, subscription snippets and saved playlist items. Use the liked videos that have category metadata to estimate the category distribution.
- Run up to three searches using groups of top profile terms, with the optional topic focus appended. Read up to ten recent uploads from each of the five most recently subscribed channels.
- Exclude known liked and saved videos, then filter candidates by availability, duration and language. Skipping a source also skips its exclusions.
- Rank by profile similarity and category affinity. Cap the result at two videos per channel and diversify to a second category when a qualifying candidate scores at least half the top score.
- Explain recommendations using matching liked videos, subscriptions and named playlists. Fewer than five usable profile records returns a cold start with a suggestion to use `search_videos`.

## Configuration and verification

The `[recommend]` weights control scoring and recency decay. Setting `half_life_days` or `likes_position_half` to zero turns off that decay. Optional keys `max_likes`, `max_subscriptions`, `max_playlists` and `max_playlist_items` lower the defaults of 200, 200, 20 and 50. The counts report playlists read and items used separately. Only individual likes, subscriptions and playlist items count toward the cold-start threshold.

The default fixture returns ten recommendations across at least two categories and uses three searches and 14 other quota units. The cold-cache upper bound is three searches and 39 other units, including batched profile reads, subscribed uploads, candidate videos and category names.

When one profile source is temporarily unavailable, recommendations can use the remaining data and include a warning. In live mode the provider reads playlist items with an API key, so private playlist items can be omitted with that warning until the provider supports authenticated playlist-item reads.

## Related

[[fr1-similarity]] [[oauth-flow]] [[synthetic-corpus-design]] [[0004-similarity-weights]] [[0006-liked-video-timestamp]]
