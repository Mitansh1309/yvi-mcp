---
title: Similar video ranking and explanations
type: research
date: 2026-11-21
author: SS
tags: [fr-1, similarity, ranking, quota]
requirements: [FR-1.2, FR-1.3, FR-1.5, FR-1.6, FR-1.7, FR-1.8, FR-1.9, NFR-PERF-6]
sources: ["../../docs/contracts.md", "../../docs/srs/SRS_YVI-MCP_v1.0.docx"]
---

## Summary

- Resolve the seed before searching so invalid, private, deleted, or unavailable references do not spend search quota.
- Search with the seed's top terms and title tokens. Three searches can return up to 140 IDs, and the channel's recent uploads can add up to 10 under the FR-1.2 cap of 150.
- Deduplicate IDs and exclude the seed before batch enrichment. `candidates_considered` counts the distinct IDs submitted for enrichment before filters are applied.
- Fit TF-IDF on the seed and eligible candidates. Rank by similarity score descending, then ID ascending, and return up to three videos per channel.
- Explain each score with up to three weighted signals. Warn when seed metadata is sparse or fewer results qualify than requested.
- A cold fixture request uses three search calls and up to six other units for seed metadata, recent uploads, batches, and a category lookup.

## Formula

With the defaults in `weights.toml`, the score is `0.55 × text cosine + 0.15 × category match + 0.15 × topic Jaccard + 0.10 × duration similarity + 0.05 × language match`, rounded to four decimal places. Duration similarity is `max(0, 1 − |ln(candidate seconds / seed seconds)| / ln(10))` for two positive durations. Missing language contributes half the language weight. Reasons are ordered by each feature's weighted contribution.

## Fixture example

For seed `LA000000001`, the service considered 34 distinct candidate IDs. A cold request for five results spent three search calls and four other quota units.

| Rank | Video ID | Score |
| --- | --- | --- |
| 1 | `LA000000023` | `0.5976` |
| 2 | `LA000000003` | `0.5851` |
| 3 | `LA000000027` | `0.5508` |
| 4 | `LA000000018` | `0.5476` |
| 5 | `LA000000025` | `0.5458` |

The first result shares the terms `rank`, `span`, and `linear`. It also matches the seed's Education category and shares a topic category.

## Related

[[tfidf-cosine]] [[synthetic-corpus-design]] [[fixture-transport]] [[0004-similarity-weights]]
