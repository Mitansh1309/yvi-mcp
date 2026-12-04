---
title: Stage 3 test strategy
type: howto
date: 2026-11-30
author: SS
tags: [testing, fixture, coverage, regression]
requirements: [TQ-1, TQ-2, TQ-3, TQ-4, TQ-5, TQ-6, TQ-7, TQ-8, NFR-QUAL-2, NFR-QUAL-8]
sources: ["../../docs/test-plan.md", "../../docs/contracts.md", "../../docs/srs/SRS_YVI-MCP_v1.0.docx"]
---

## Summary

- Run fixture tests for PRs and use the separate budgeted workflow for real YouTube smoke tests.
- Verify feature edge cases through MCP. The generated corpus includes a mixed-topic channel with zero uploads so the channel tool can test its metadata-only fallback.
- Require a non-empty explanation for each ranked similar video, similar channel, recommendation, and search result.
- Link each tested requirement to a test marker. Use inspection evidence where a requirement needs manual verification.
- Record skill evaluation evidence and add a regression test for each significant defect.

## Related

[[fixture-transport]] [[synthetic-corpus-design]] [[calibration-results]] [[fr4-engagement]] [[0010-synthetic-fixtures]] [[0012-branching-and-merge]]
