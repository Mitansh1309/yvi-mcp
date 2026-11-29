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
- Search weights in steps of 0.05 with at least 0.05 for every signal and at least 0.30 for text. The selected weights raised mean nDCG@10 from 0.8883 to 0.9113, meeting the 0.02 threshold for applying the FR-1 weights.
- Fitting the unconstrained grid on three seeds per topic picked 0.95 language weight. Reversing the split picked 0.95 topic weight. The constrained grid improved held-out nDCG@10 by 0.0153 and 0.0229 in the two directions.

## Related

[[0004-similarity-weights]] [[fr1-similarity]] [[synthetic-corpus-design]]
