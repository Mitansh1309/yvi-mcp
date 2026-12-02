# brain-ingest evaluation results, Day 9

- **Date:** 2026-11-30
- **Client:** Claude Desktop, Code tab, on a scratch `git worktree` of `d09/sh-evals-review` (discarded afterwards)
- **Check:** `validate_brain.py` on the scratch root after the run: `validate_brain: OK`
- **Result:** 3/3 pass

| # | Case | Result | Note created | Notes |
|---|------|--------|--------------|-------|
| 1 | URL | Pass | `inbox/youtube-playlistitems-insert.md` (research) | 6-bullet summary in own words; cost, scopes, required fields, error reasons; links to [[youtube-api-methods]] and [[youtube-quota-model]] |
| 2 | File | Pass | `inbox/security-controls-summary.md` (summary) | 8 bullets, one per threat area; requirement IDs taken from the file's map; no tables copied |
| 3 | Pasted text | Pass | `inbox/claude-desktop-store-config.md` (howto) | `sources: ["pasted text"]`; no account IDs or other personal data from the pasted config copied |

## Excerpts

Log rows appended by the run:

```
| 2026-11-30 | brain-ingest | SH | [[youtube-playlistitems-insert]] | Cost, scopes, fields and error reasons of playlistItems.insert |
| 2026-11-30 | brain-ingest | SH | [[security-controls-summary]] | The eight threats and their controls from docs/security.md |
| 2026-11-30 | brain-ingest | SH | [[claude-desktop-store-config]] | Where the Store build keeps its config and how to add the server |
```

Case 1 summary (first bullets):

> - `playlistItems.insert` adds one item to a playlist and costs 50 quota units per call.
> - It needs a write-capable scope: `youtube`, `youtube.force-ssl` or `youtubepartner`; `youtube.readonly` is not
>   enough.

## Findings

None. The skill's steps and template were enough for all three input kinds.
