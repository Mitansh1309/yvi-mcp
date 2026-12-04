---
title: SDLC stages and the team second brain
type: research
date: 2026-11-19
author: SH
tags: [sdlc, brain, process]
requirements: [SB-1, SB-3, SB-4, SE-3]
sources: ["https://fortelabs.com/blog/basboverview/", "https://adr.github.io/"]
---

## Summary

- The project follows four SDLC stages: Requirements (closes Day 1), Design (Day 3), Testing and CI (Day 9), Review and
  demo (Day 11).
- The second brain is the team's shared memory for the build: research, decisions, AI sessions and reviews.
- Every artefact that records a decision points back at the notes it used, so the reasoning can be traced.
- ADRs in `docs/adr/` and every `SKILL.md` must end with a `## Brain sources` section that links real notes.
- Validators run in CI so a broken link or a malformed note fails the PR instead of rotting quietly.
- `AGENTS.md` tells AI assistants how to work in the repo and to record significant sessions as `ai-session` notes.
- Notes are changed through pull requests like code, so the git history shows who wrote what.

## Key facts

- Note types: research, decision, ai-session, review, summary, howto, moc.
- Authors are the four member codes: MS, PK, SS, SH.
- Three brain skills support the loop: `brain-ingest` (capture), `brain-refine` (organise), `brain-query` (answer
  from notes only).
- Stage 1 needs at least 10 research notes made with `brain-ingest`.
- `log.md` records every skill run: date, skill, author, notes, summary.

## Related

[[para-method]] [[agent-skills-format]] [[project-statement-summary]] [[yvi-mcp]] [[0012-branching-and-merge]]
