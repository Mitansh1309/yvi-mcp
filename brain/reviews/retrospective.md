---
title: Project retrospective (Days 1–11)
type: review
date: 2026-12-04
author: SH
tags: [review, retrospective, process, metrics]
requirements: [SB-2, NFR-QUAL-2, TQ-8]
sources: ["git log origin/main", "docs/defect-log.md", "docs/traceability.md", "docs/test-report.md"]
---

## Summary

- Four people built a YouTube MCP server with 13 tools, 5 skills, 12 ADRs and a 50-note vault in eleven working
  days, merging 49 pull requests with no direct pushes of code to `main`.
- The fixed contracts (`docs/contracts.md`) and the producers-first merge order let four people build in parallel
  from Day 2 without waiting on each other; integration days slipped by hours, not days.
- Review on every PR found the hardest bugs before they shipped, and each new kind of test suite found a new class
  of defect.
- The weakest areas were live performance (two tools over the 10-second target), result quality on real YouTube
  data, and keeping generated files (`docs/traceability.md`) from conflicting at the end of each day.

## Key facts

**Metrics** (`main`, 2026-12-04):

| Metric | Value |
|---|---|
| Pull requests merged | 49 |
| Tests collected | 1,141 |
| Line coverage, `src/yvi_mcp` | 98% (4,249 statements, 45 missed) |
| Defects logged with a fix PR and regression test | 21 (`docs/defect-log.md`) |
| `fix:` commits | 19 |
| SRS IDs with a test or inspection entry | 164 of 164 |
| ADRs / vault notes / skills | 12 / 50 / 5 |
| Skill evaluation cases | 14, all passing after 2 skill fixes |

**What went well**

- **Contracts first.** Signatures, error codes and file paths fixed on Day 1 meant a service and its tool could be
  written on the same day by different people (Days 4–7), and reviews checked against one document.
- **Fixture mode.** The synthetic corpus and fault injection made every feature testable offline, so CI never spent
  quota and the live budget went only to Day 10 checks ([[fixture-transport]], [[synthetic-corpus-design]]).
- **Review as the main quality tool.** Selection optimality, a token comparison crash and two concurrent creates
  both writing were all caught in review ([[stage-3-review]]).
- **Safety by construction.** One write path, a confirmation gate with two mechanisms, read-only by default in
  fixture mode, and a write-path audit test; no live run wrote anything without a yes ([[fr5-creation-safety]]).
- **Evaluating skills in a real client** found wording gaps that unit tests could not ([[sk1-eval-d08]]).

**What to change next time**

- **Run live earlier.** Re-uploads ranked as similar videos, a channel's own language channels, Shorts-skewed
  lengths, planner filler and slow sequential reads only showed up against real YouTube data on Day 10. A small live
  smoke run on Days 5–7 would have surfaced them while the owners were still on those modules.
- **Do not hand-merge generated files.** `docs/traceability.md` conflicted on most end-of-day merges. Regenerate it in
  CI or after merging, instead of committing it in every PR.
- **Every change goes through a PR,** docs included; one report went straight to `main` on Day 10.
- **Pick the demo account early.** The Claude Desktop live run used an account without a YouTube channel, so
  recommendations and engagement could only be shown empty there.
- **Set a minimum relevance in the planner from the start,** instead of letting the knapsack fill the window with
  whatever fits ([[interop-findings]], finding 8).
- **Write evaluation cases with the skill,** not after it; both skill fixes came from cases written days later.

## Related

[[stage-4-review]] [[stage-3-review]] [[docs-review]] [[test-strategy]]
