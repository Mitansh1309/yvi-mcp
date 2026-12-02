# brain-refine evaluation results, Day 9

- **Date:** 2026-11-30
- **Client:** Claude Desktop, Code tab, on a scratch `git worktree` of `d09/sh-evals-review` (discarded afterwards)
- **Starting point:** the three notes from the brain-ingest evals, plus a planted duplicate and two planted broken
  links. Before the run: `validate_brain: 2 problem(s)` (`[[mcp-overview]]`, `[[youtube-quota]]`).
- **Result:** 3/3 pass, after one skill fix (see Findings)

| # | Case | Result | Notes |
|---|------|--------|-------|
| 1 | Duplicate | Pass | `playlistitems-insert-notes.md` merged into the older `youtube-playlistitems-insert.md`: kept its `invalidContentDetails` fact, added `FR-5.11`; duplicate deleted (its broken `[[youtube-quota]]` link went with it) |
| 2 | Broken link | Pass after fix | `[[mcp-overview]]` repaired to [[mcp-basics]]; first validator run then failed on the log row (see Findings); passed after the row was corrected |
| 3 | Inbox move | Pass | research, summary and howto notes moved to `resources/`; all three linked from `index.md`; inbox left with `.gitkeep` only |

Final check on the scratch root: `validate_brain: OK`.

## Findings

1. **Fixed.** The log row for the link repair wrote the old name as a wiki link (`[[mcp-overview]]`), and
   `validate_brain.py` checks links in `log.md` too, so the run re-introduced the broken link it had just
   repaired. `SKILL.md` step 6 now says to write removed or renamed note names in backticks, not as links.
2. **Note.** `validate_brain.py` does not detect duplicate titles; duplicates are found only by the skill's step 3.
