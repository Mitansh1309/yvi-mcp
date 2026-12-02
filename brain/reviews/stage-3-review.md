---
title: Stage 3 review (testing and CI)
type: review
date: 2026-11-30
author: SH
tags: [review, stage-3, testing, ci, metrics]
requirements: [SB-2, TQ-4, TQ-7, SK-7, NFR-QUAL-2]
sources: ["docs/daily/day-05.md", "docs/security.md", "skills/video-to-playlist/evals/results-D08.md", "git log origin/main"]
---

## Summary

- Stage 3 (Days 4–9) took YVI-MCP from a platform to a complete, tested server: all five features (FR-1 to FR-5),
  the lookup tools (FR-8), quota and cache (FR-7), sign-in with incremental write scope (FR-6), every tool,
  resource and prompt, and the five skills.
- The write path is a single audited module: confirmation token or in-client confirmation, quota pre-check, private
  by default, per-item failures, idempotent replay and resume (FR-5.8 to FR-5.13).
- Testing grew to 1,053 tests (unit, integration, e2e, security, performance, plus live tests skipped without a
  key) at 98% line coverage of `src/yvi_mcp`, with property tests for selection and fuzzing for every tool schema.
- CI runs on every PR: ruff, the full suite, the validators, gitleaks and pip-audit, and from Day 8 the local-check
  job on three operating systems and the coverage gate.
- Skills were tested in real clients: video-to-playlist 5/5 in Claude Desktop (Day 8), the three brain skills 9/9
  (Day 9). Both rounds found a skill gap that was fixed the same day.
- 15 `fix:` commits reached `main` in the stage, most found by review or by a new test suite rather than by users.

## Key facts

**What was built** (daily report: [Day 5](../../docs/daily/day-05.md); the other days' reports were not yet in
`docs/daily/` at the time of writing):

| Day | Built |
|---|---|
| 4 | Planner core (candidates, filters, knapsack selection), lookup tools, OAuth, similar videos |
| 5 | Cache and quota CLI, similar channels, plan preview and plan store, resources and prompts |
| 6 | Playlist creator (only write path), recommendations, write scope and read-only mode, playlist tools with elicitation |
| 7 | Engagement analysis, playlist analysis and skill draft, live tests and observability, final tool reference |
| 8 | Large corpus and performance tests, security suite, video-to-playlist evals and packaging, local-check and coverage gate |
| 9 | Negative tests per area, brain skill evals, traceability, vault refine |

**What failed, and what fixed it:**

- Selection (Day 4 review): rounding durations up lost exact totals, and "drop the lowest and re-run" missed sets
  within `max_items`. Fixed with an item-count dimension in the knapsack; the contract was updated to match.
- Confirmation tokens (Day 5 review): a non-ASCII token crashed `compare_digest`. Fixed by comparing UTF-8 bytes.
- Creator (Day 6): a cached playlist listing could make a resumed run insert duplicates; resume now skips the
  cache. Review then found two concurrent creates could both pass validation; creation is now one call per plan.
- Security suite (Day 8): API keys appeared in HTTP library logs; every log record is now redacted at creation.
- Skills: video-to-playlist kept calling tools after a private seed (Day 8); brain-refine re-broke a link it had
  repaired by naming it in the log (Day 9). Both fixed in `SKILL.md`.
- Curation negative tests (Day 9): a maximum video length below the minimum was accepted, an unknown language did
  not list the supported names, and `analyse_playlist` accepted an expired plan. All three fixed.

**Metrics** (main plus this branch, 2026-11-30):

| Metric | Value |
|---|---|
| Tests collected | 1,053 |
| Line coverage, `src/yvi_mcp` | 98% (4,234 statements, 47 missed) |
| `fix:` commits on `main` in Stage 3 | 15 |
| Skill eval cases run | 14 (5 SK-1 + 9 brain), all passing after 2 skill fixes |
| `day_gate.py --day 9` on this branch | PASS |

**Lessons:**

- Review on every PR found the hardest bugs (selection optimality, token crash, concurrent creates); keep the
  45-minute review rule.
- A new kind of test suite finds a new class of bug: property tests (selection), security (log leaks), negative
  tests (validation gaps), client evals (skill wording).
- Write skill stop conditions for data-level failures (items in an `errors` list) as explicitly as for tool errors.
- Caches need a fresh-read path for anything that decides a write.
- Producers-first merge order (R1) kept same-day integrations on schedule.

## Related

[[sk1-eval-d08]] [[security-review]] [[fr5-selection-algorithm]] [[fr5-creation-safety]] [[skill-testing]] [[0012-branching-and-merge]]
