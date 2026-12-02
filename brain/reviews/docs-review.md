---
title: Documentation review (Day 10)
type: review
date: 2026-12-02
author: SH
tags: [review, docs, user-guide, skills, brain]
requirements: [SE-7, SK-1, SK-6, SB-1, SB-6]
sources: ["docs/user-guide.md", "docs/skills.md", "README.md", "brain/index.md"]
---

## Summary

- `docs/user-guide.md` is written for users, not developers: getting started, one example conversation per
  feature (FR-1 to FR-5 and SK-1), how confirmation works, privacy, quota in plain words and a troubleshooting
  table keyed by error code.
- The FR-1 to FR-5 examples are the server's real answers in fixture mode, captured through an MCP client, shortened
  only where marked. The SK-1 example is the Day 8 Claude Desktop run. Screenshots from the Day 10 interoperability
  run are to be linked when they reach `docs/img/`.
- `docs/skills.md` covers all five skills: building the zips, installing in Claude Desktop or claude.ai (upload) and
  in Claude Code (copy the folder), and how to use and check each one.
- Install, client setup, live mode and sign-in stay in the README; the guide links there instead of repeating them,
  so there is one place to update.
- The brain index already linked every note and ADR after the Day 9 refine; this pass added ADR links to 19 notes
  whose subject an ADR decides.

## Key facts

- Cross-checked against the code and other docs: cache lifetimes match [[cache-policy]] (24 h details, 6 h searches,
  15 min personal data, 30-day cap); quota costs match [[youtube-quota-model]] and the B7 estimates; the
  confirmation steps match [[fr5-plan-lifecycle]] and [[confirmation-ux]].
- The troubleshooting table covers the six cases the plan asks for (quota exhausted, 7-day sign-in expiry, no
  channel, rate limited, not found, read-only mode) plus `CONFIRMATION_REQUIRED` and `CONSTRAINTS_UNSATISFIABLE`.
- Notes per author (frontmatter `author`, all of `brain/`, 2026-12-02): MS 11, PK 11, SS 10, SH 15. Every member has
  at least 8 (SB-6).
- ai-session notes per author: MS 1, PK 2, SS 0, SH 0. The "at least one ai-session note each" part of SB-6 is not
  met for SS and SH and is left open in the gate issue.
- Every note has `requirements` filled in; every note and ADR is linked from `brain/index.md`.

## Related

[[stage-3-review]] [[sk1-eval-d08]] [[skill-testing]] [[client-setup]]
