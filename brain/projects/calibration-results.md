---
title: Day 8 video similarity calibration
type: research
date: 2026-11-29
author: SS
tags: [similarity, calibration, ndcg]
requirements: [TBD-4, FR-1.3, NFR-PERF-4]
sources: ["../../docs/contracts.md", "../../docs/adr/0004-similarity-weights.md", "../../tests/data/labelled_pairs.json"]
---

## Summary

- Evaluate five seeds from each of the six regular topics. Use the fixture provider's actual FR-1 candidates and the service's rounded scores, video-ID tie-break, and channel cap.
- Assign grade 1 to other videos in the seed topic and grade 2 when the titles also share a subtopic keyword. The title's topic prefix is excluded when comparing keywords.
- Search weights in steps of 0.05. The best configuration raised mean nDCG@10 from 0.8883 to 0.9134. The improvement of 0.0251 met the 0.02 threshold for applying the FR-1 weights.
- The chosen weights concentrate on topic overlap. The labels measure topic relevance on the synthetic corpus and do not include separate relevance judgments about video length or language.

## Related

[[0004-similarity-weights]] [[fr1-similarity]] [[synthetic-corpus-design]]
