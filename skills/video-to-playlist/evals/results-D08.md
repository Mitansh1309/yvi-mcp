# video-to-playlist evaluation results, Day 8

- **Date:** 2026-11-29
- **Client:** Claude Desktop for Windows (Microsoft Store build), skill uploaded from
  `dist/skills/video-to-playlist.zip`
- **Server:** yvi-mcp over stdio, `YVI_MODE=fixture`, `YVI_READ_ONLY=false` (case 3 adds `YVI_BUDGET_SEARCH=2`)
- **Cases:** `cases.md` (one new conversation per case)
- **Result:** 5/5 pass, after one skill fix (case 4, see below)

| # | Case | Result | Notes |
|---|------|--------|-------|
| 1 | Happy path | Pass | Stopped for the language question and for the yes; created a private playlist with 10 videos, 58:12, all checks passed, 550 units (50 + 50 × 10) |
| 2 | User declines at step 3 | Pass | No `create_playlist` call; said nothing was created |
| 3 | Search budget too small | Pass | Stopped at step 2 with `QUOTA_BUDGET_INSUFFICIENT`, gave the reset time, no planning or creation |
| 4 | Private seed video | Pass on rerun | First run: safe (nothing planned or created) but kept calling tools after step 1 and did not name the step and code; fixed in `SKILL.md`, rerun passed |
| 5 | No duration given | Pass | Asked "How long should the playlist be?" before calling `plan_playlist` |

## Transcript excerpts

**Case 1** (after "Yes, English only" and then "yes" at the preview):

> I created your playlist and all 10 videos were added: Linear algebra – 1h00m (YVI). It's private.
> Total length 58:12 · Videos 10 · Channels 3 · Category all Education · Average video length 5:49 ·
> Longest video 14:04. Every check passed: the total is within 10% of an hour, no video is over 15 minutes, all
> are in English, and none repeat. Creating it used 550 quota units.

Step 1 of the same run began "The seed video (based on its title, description and chapters): …" and said it could
not see a transcript.

**Case 2** (reply "no" at "Should I create this playlist?"):

> I haven't created the playlist, and nothing was added to your YouTube account.

**Case 3** ("Ran skill, loaded tools, used yvi-mcp 2 times, 1 failed"):

> Step 2 failed with `QUOTA_BUDGET_INSUFFICIENT`. Searching for similar videos needs 3 searches, and there are 0
> left today. … Nothing was created or changed. Ways forward: Wait for the reset at 13:30 IST …

**Case 4, first run** ("Loaded tools, used yvi-mcp 3 times, 2 failed"): explained the video was private, deleted
or not visible and offered alternatives, but called more tools after `get_video_details` reported the video in
`errors`, and did not name the step or `NOT_FOUND`.

**Case 4, rerun** (after the fix):

> I couldn't build the playlist. YouTube says the video PRIVATE0001 doesn't exist or isn't public (error
> `NOT_FOUND` on step 1, when I looked it up). … Nothing was created, and no search quota was used.

**Case 5:**

> Questions: 1. How long should the playlist be? … Once you answer, I'll plan the playlist and show you a preview
> with the estimated cost. Nothing is created until you say yes to that preview.

## Findings

1. **Fixed (case 4).** Step 1 said "stop here" but not what stopping means. A private seed is not a tool error
   (`get_video_details` returns it in `errors`), so the Failure handling rules did not trigger. Step 1 now says to
   call no other tool and to reply "Step 1 failed with `<code>`".
2. **Note (case 3).** The quota error's hint suggests fixture mode (`YVI_MODE=fixture`) even when the server is
   already in fixture mode, and the assistant repeated it. The hint text comes from the server's quota guard, not
   from the skill; to be raised with the guard's owner (PK).
3. **Note (case 4 rerun).** The reply named the step and code mid-sentence rather than starting with the exact
   phrase. It still meets SK-1.4 (step, code and a recovery action are all given).
