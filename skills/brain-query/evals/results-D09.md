# brain-query evaluation results, Day 9

- **Date:** 2026-11-30
- **Client:** Claude Desktop, Code tab, on the vault of `d09/sh-evals-review` (read only)
- **Result:** 3/3 pass

| # | Case | Result | Notes |
|---|------|--------|-------|
| 1 | Known fact | Pass | Both quota models and the reset time given, each cited to [[youtube-quota-model]] and [[0009-quota-model]] |
| 2 | Unknown fact | Pass | "Not in the brain" for a cloud provider; cited what the vault does record ([[0005-stdio-only]]) |
| 3 | ADR skeleton | Pass | All six parts in the B12 order; facts from [[agent-skills-format]] and [[skill-testing]], both listed under Brain sources |

## Excerpts

**Case 1:**

> Under Google's documented model, a `search.list` call takes 1 call from a separate bucket of 100 searches per day
> and does not touch the 10,000 units; under the project brief it costs 100 of the 10,000 units
> ([[youtube-quota-model]]). The server supports both and defaults to buckets ([[0009-quota-model]]). The quota
> resets at midnight Pacific Time, 13:30 IST in November ([[youtube-quota-model]]).

**Case 2:**

> Not in the brain: no note names a cloud provider or a deployment target. What the vault does record is that
> clients start the server themselves over stdio and nothing listens on a port ([[0005-stdio-only]]).

**Case 3 (start of the draft):**

> # ADR-NNNN: Package skills as zip files
> ## Status
> Proposed, 2026-11-30
> ## Context
> Claude apps install a skill uploaded as a folder whose entry point is `SKILL.md` ([[agent-skills-format]]) …
> ## Brain sources
> [[agent-skills-format]] [[skill-testing]]

## Findings

None.
