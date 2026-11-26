---
title: Similar channel profiles and ranking
type: research
date: 2026-11-25
author: SS
tags: [fr-2, channels, similarity, quota]
requirements: [FR-2.1, FR-2.2, FR-2.3, FR-2.4, FR-2.5, FR-2.6, NFR-PERF-6, NFR-QUAL-8]
sources: ["../../docs/contracts.md", "../../docs/srs/SRS_YVI-MCP_v1.0.docx"]
---

## Summary

- Resolve the seed through lookup. A legacy `/c/` reference spends one search during resolution, leaving up to two for candidate discovery.
- Build a profile from channel metadata and up to 25 recent public uploads. Retain country and default language when present.
- Scores combine text similarity, topic overlap, category mix, and the similarity of median upload durations. Subscriber count is available for display only when public.
- Shortlist at most 20 candidates using channel metadata before fetching their uploads. Sort final results by score descending and ID ascending.
- Explain positive weighted contributions using shared terms, topics, category mix, and typical length. Missing uploads still allow metadata-based ranking.

## Key facts

Category shares count classified uploads. Duration uses the median of positive durations. The profile records uploads per 30 days over the observed date span, using a minimum span of 30 days. Upload frequency, country, and language provide profile context. The four scoring signals and their defaults are recorded in [[0004-similarity-weights]].

With seed `@la_channel1`, the two highest-ranked channels were `UCLA00000000000000000003` at `0.9130` and `UCLA00000000000000000002` at `0.9026`. The cold fixture run used three searches and nine other quota units.

## Related

[[fr1-similarity]] [[fr8-lookup]] [[synthetic-corpus-design]]
