---
title: Stage 4 review (review and demo)
type: review
date: 2026-12-04
author: SH
tags: [review, stage-4, demo, release, traceability]
requirements: [SB-2, FR-5.9, NFR-QUAL-5, NFR-PERF-2, NFR-QUAL-6, SB-6]
sources: ["docs/demo-trace-fr5.md", "docs/interop-report.md", "docs/test-report-live.md", "docs/verification-by-inspection.md", "docs/traceability.md"]
---

## Summary

- Stage 4 (Days 10–11) turns a tested server into a demonstrable release: live runs against the real API, the
  interoperability matrix, the user and skills guides, the requirement walk-through, then the v1.0.0 release and
  two timed rehearsals.
- Every feature ran live on Day 10. FR-1 to FR-5 were demonstrated from at least two of Claude Desktop, MCP Inspector
  and Claude Code; a real private playlist was created through the confirmation token and deleted; logout purged
  personal data. TBD-8 is closed in [[0008-interop-clients]].
- The FR-5.9 walk-through (`docs/demo-trace-fr5.md`) follows one requirement from the SRS through
  [[mcp-elicitation]], [[confirmation-ux]] and [[0007-mcp-revision-and-confirmation]] to the code, the two
  elicitation e2e tests and PRs #8, #21, #30, #32, #39 and #53.
- Users have a guide with real outputs and live screenshots, a skills installation guide, and a README that is the
  single install path.
- `gen_traceability.py --check` covers all 164 SRS IDs with a test or an inspection entry; the Day 10 gate passed
  with nothing skipped.

## Key facts

**Open at the start of Day 11** (from the inspection record and the live report):

| Item | State | Owner |
|---|---|---|
| NFR-PERF-2: `find_similar_channels` and `recommend_videos` take 13–15 s cold, over the 10 s target | Partial; cause found (sequential reads), tracked in #52 | PK |
| NFR-QUAL-6: timed first-time setup from the README | Partial; fixture install measured, walkthrough not run | PK, SS |
| SK-7: local-check has no evaluation set | Partial | MS |
| SB-6: at least one ai-session note per member | Not met for SS and SH (counts in [[docs-review]]) | SS, SH |
| Interop findings 6–10: result quality (re-uploads, own-language channels, planner filler, language metadata, SK-1.1 wording) | Recorded in [[interop-findings]] with owners; not release blockers | SS, SH |

**Still to do on Day 11, in merge order:** security sign-off (PK), this review (SH), release and tag `v1.0.0`
(MS), acceptance checklist with every SRS ID ticked (SS), then two rehearsals of the 25-minute demo.

**Live brain-query demo.** Question: *"Why do we use a confirmation token as well as elicitation?"*
The answer the vault supports, with its citations:

- Elicitation lets the client show the user a confirm form during the tool call, so the "yes" happens in the
  client's UI and not in text the model could produce ([[mcp-elicitation]], [[0007-mcp-revision-and-confirmation]]).
- Not every client implements elicitation (AS-2), so the server cannot rely on it alone; without it, the plan's
  single-use token proves the preview was shown, and it is bound to the plan's content and expires after 15 minutes
  ([[0007-mcp-revision-and-confirmation]], [[fr5-plan-lifecycle]], [[confirmation-ux]]).
- Clients behave differently in practice: headless Claude Code advertises elicitation but cannot display it, so the
  server receives a decline and writes nothing; the token is what keeps such clients able to create a playlist
  ([[interop-findings]]).
- Either way, video text never counts as a confirmation, and a confirmed create still passes the quota pre-check and
  write-scope check before any insert ([[confirmation-ux]], [[fr5-creation-safety]]).

A good answer cites at least [[0007-mcp-revision-and-confirmation]] and [[confirmation-ux]]; anything outside these
notes should be "not in the brain".

## Related

[[stage-3-review]] [[retrospective]] [[interop-findings]] [[live-verification]] [[docs-review]]
