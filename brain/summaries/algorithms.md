---
title: Ranking, engagement and playlist algorithms
type: summary
date: 2026-12-04
author: SS
tags: [algorithms, ranking, recommendations, engagement, playlists]
requirements: [SE-2, NFR-QUAL-8]
sources: ["docs/algorithms.md", "src/yvi_mcp/data/weights.toml", "docs/adr/0004-similarity-weights.md"]
---

## Summary

- [Algorithms guide](../../docs/algorithms.md) records the implemented formulas and worked fixture
  examples for video and channel similarity, recommendations, engagement and playlist planning.
- Video similarity uses five configurable features. Day 8 calibration retains each feature and
  improves mean fixture nDCG@10 by 0.0230. Channel similarity also uses upload profiles.
- Recommendations weight likes, subscriptions and saved items with decay and explain matches
  from profile signals. Engagement uses a separate sample, tracks denominators and reports
  YouTube publication dates as the proxy for like dates.
- The playlist selector maximizes relevance over 10-second duration units under an item cap and
  checks exact seconds before returning a plan. Creation requires a separate confirmed call.

## Related

- [[tfidf-cosine]]
- [[calibration-results]]
- [[fr3-recommendations]]
- [[fr4-engagement]]
- [[fr5-plan-lifecycle]]
