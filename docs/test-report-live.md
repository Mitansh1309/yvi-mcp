# Live test report (Day 10)

Live verification against the real YouTube Data API v3 (TQ-5, Appendix D4): performance, the private playlist write
test, sign-in expiry and logout. Interoperability on the three clients is in [interop-report.md](interop-report.md).

- **Date:** Friday 4 Dec 2026, 20:00–21:40 IST, from India.
- **Run by:** PK, on Windows 11, Python 3.12, MCP Python SDK 1.30.0, `main` at `1c79df7` plus this branch.
- **Account:** PK's Google test-user account, which has a YouTube channel (profile at the time: 198 likes,
  200 subscriptions, 12 playlists).
- **Quota used today on this install:** 42 searches and 1,256 units (from `uv run yvi-mcp quota status`); see
  [Quota used](#6-quota-used).

## Summary

| Area | Requirement | Result |
|---|---|---|
| Similar videos, live | FR-1, NFR-PERF-2 | Pass: 3.0 s cold |
| Similar channels, live | FR-2, NFR-PERF-2 | Works; **over the 10 s target** (13.3–14.9 s cold). One cause fixed here, the rest tracked |
| Recommendations, live | FR-3, NFR-PERF-2 | Works; **over the 10 s target** (13.0–14.3 s cold). Cause found, fix tracked |
| Engagement, live | FR-4, NFR-PERF-3 | Pass: 10.3 s with a fully cold cache (target 15 s) |
| Plan a playlist, live | FR-5, NFR-PERF-2 | Pass: 2.9 s cold; 17 videos, 59:29, all six checks passed |
| Create a private playlist | FR-5, FR-6.2, NFR-SAFE-1 | Pass: created private, 17/17 videos, verified on youtube.com, then deleted |
| Write scope only when needed | FR-6.2 | Pass, with a finding: see [section 2](#2-private-playlist-write-test-fr-5-fr-62) |
| Sign-in expiry and re-sign-in | CON-5 | Pass |
| Logout | FR-6.5, NFR-SEC-6 | Pass: token revoked, 0 personal rows left in the cache |
| Account without a channel | CON-6 | Detected live (SH's account); `CHANNEL_REQUIRED` on create shown in fixture tests |
| Setup from the README in under 30 min | NFR-QUAL-6 | Partial: fixture-mode install and first lookup measured (SS, macOS); timed walkthrough not run |

## 1. Live performance (NFR-PERF-2, NFR-PERF-3)

**Method.** `uv run python scripts/live_smoke.py --oauth --perf` empties the response cache before each run, then
times `find_similar_videos` (`dQw4w9WgXcQ`), `find_similar_channels` (`@3blue1brown`), `recommend_videos` and
`plan_playlist` ("1 hour of linear algebra, no video over 10 minutes, in English"). Runs 1 and 2 passed
`max_results=5`; run 3 uses the default parameters NFR-PERF-2 names. `max_results` only changes how many ranked
results are returned: the ledger shows the same API calls either way. Run 2's times come from the quota ledger,
because the terminal cut its table off.

| Tool | Run 1 (20:11) | Run 2 (20:16) | Run 3 (21:05, after the fix) | p95 (nearest rank) | Target 10 s |
|---|---|---|---|---|---|
| `find_similar_videos` | 3.0 s | 3.0 s | 3.0 s | 3.0 s | Pass |
| `find_similar_channels` | 14.9 s | 13.6 s | 13.3 s | 14.9 s | **Fail** |
| `recommend_videos` | 14.3 s | 13.0 s | 13.1 s | 14.3 s | **Fail** |
| `plan_playlist` | 2.9 s | not run | not run | 2.9 s | Pass |

`plan_playlist` did not run in runs 2 and 3: the budget guard refused it before any request
(`QUOTA_BUDGET_INSUFFICIENT`), because the day's search budget was nearly used. That is the guard working as
designed (FR-7.3). `analyse_engagement` with a fully cold cache took **10.3 s** (31 units, 21:02), within NFR-PERF-3's
15 s.

**Why two tools miss the target.** Re-running each tool with every response already cached takes 0.4 s for
`recommend_videos` and under 0.1 s for `find_similar_videos` and `plan_playlist`, so local computation is not the
problem (NFR-PERF-4). The time is YouTube round trips made one after another, at 0.2–0.6 s each from India:

- `recommend_videos` makes about 33 requests: 4 pages of likes, 4 pages of subscriptions, the playlist list, one
  request per playlist (12), 3 searches, 5 channel-upload lists and 4 video batches.
- `find_similar_channels` makes 36–40 requests: two for every one of its 20 shortlisted candidate profiles (upload
  list, then video details), plus the seed, three searches and the candidate batch.

**Defect found and fixed in this PR** ([defect log](defect-log.md) row 21). In run 1, 13 of the 20 shortlisted
channels reported `videoCount: 0`, yet the tool asked YouTube for each one's upload list. Each answer is a 404, and
errors are never cached, so even a repeated call paid 13 units and about 4.7 s (measured: a fully cached repeat took
4.9 s instead of under 1 s, against NFR-PERF-1). Channels that report 0 videos now keep a metadata-only profile
without that request. Two regression tests in `tests/integration/test_similar_channels.py` fail without the fix.

**Still open.** With the empty channels skipped, the shortlist fills with channels that have uploads, so run 3 still
made 40 requests in a row. The remaining fix is to run independent reads in parallel (candidate profiles in
`find_similar_channels`; playlists and channel uploads in `recommend_videos`) with a small worker pool, which needs
the per-call quota attribution (`current_call`) carried into the worker threads. It is tracked in #52 as a separate
change with its own review and re-measurement, not rushed into this report.

## 2. Private playlist write test (FR-5, FR-6.2)

The test started from a **read-only** sign-in (`youtube.readonly`). It was driven by a small MCP client over stdio,
the path a client without confirmation dialogs uses: `plan_playlist`, then `create_playlist` with the plan's
`confirmation_token`.

1. **Plan (21:07).** 17 videos, 59:29, all six checks passed (total duration, longest and shortest video, language,
   video count, no duplicates). 5 searches.
2. **First create (21:07).** The write scope was missing, so the server asked for it on the spot (FR-6.2). No answer
   reached it within 120 s, so it returned `INSUFFICIENT_SCOPE` with the hint `Run: uv run yvi-mcp auth login
   --write`, as FR-6.2 requires. Nothing was sent to YouTube and no write quota was spent.
3. **Grant (21:21).** `uv run yvi-mcp auth login --write` added the write scope and kept the read scope: the token
   then held `youtube` and `youtube.readonly` (incremental consent).
4. **Second create (21:22).** Created **"Linear algebra – 1h00m (YVI)"**, **private**, 17 of 17 videos inserted, none
   failed, in 17.8 s, costing 900 units (50 + 17 × 50, exactly the plan's estimate). The plan's searches came from the
   cache, so it cost no further search.
5. **Verified** on youtube.com and with `playlists.list?mine=true` (private, 17 items), then **deleted by the account
   owner** on youtube.com.

![The private playlist on youtube.com](img/day10-live-playlist.png)

**Finding.** When the server runs inside an MCP client, its standard output carries the protocol, so it cannot print
the Google sign-in link; it can only open the browser. If the browser does not come to the front, the user sees
nothing until the 120 s timeout. The fallback works and is what the hint says, but the server could also write the
link to its log on stderr, which every client shows in its server log. Tracked as a follow-up.

## 3. Sign-in expiry, re-sign-in and logout (CON-5, FR-6.5, NFR-SEC-6)

- **Expiry (CON-5).** The stored sign-in had passed Google's 7-day limit for Testing-mode apps: refreshing it
  returned `AUTH_REQUIRED` with "Sign-in expired (Testing-mode tokens last 7 days)". `uv run yvi-mcp auth login`
  restored it; the cache and the quota ledger were untouched.
- **Logout (FR-6.5).** `uv run yvi-mcp auth logout` printed "Signed out: token revoked with Google, deleted locally,
  1 cached personal items purged." Afterwards the cache held **0** per-user rows (80 public rows stay, by design), and
  `auth status` showed "Signed in: no".
- **No secret in the logs (NFR-SEC-1).** Every logged request URL showed `key=[REDACTED]`.

## 4. Account without a YouTube channel (CON-6)

SH's test-user account has no YouTube channel. In his live Claude Desktop run (see the
[interop report](interop-report.md)), `auth_status` reported that the account has no channel, and
`recommend_videos` and `analyse_engagement` explained the empty profile instead of failing. He declined at the
confirmation, so no playlist insert was attempted with that account and `CHANNEL_REQUIRED` was not observed live.
The fixture tests cover that path:
`integration/test_negative_platform.py::test_create_without_a_youtube_channel_is_channel_required` and
`integration/test_playlist_creator.py::test_no_channel_leaves_the_plan_valid`.

## 5. Setup-time test (NFR-QUAL-6)

SS measured a fixture-mode setup on macOS ([test report](test-report.md), #49):

| Step | Time |
|---|---|
| Install the locked dependencies (Git, uv, existing uv cache) | 8.79 s |
| Start an MCP client and get a successful `get_video_details` for `LA000000001` | 1.62 s |

These are machine timings of the steps, not the timed walkthrough the plan describes: a member who did not write
the README following it alone, from opening it to the first lookup in Claude Desktop, with every stumble noted. That
walkthrough was not run, so NFR-QUAL-6 is partly verified.

## 6. Quota used

| Bucket | Used today (this install) | Day 10 budget (Appendix D4) |
|---|---|---|
| Searches | 42 | 30 |
| Units | 1,256 | 3,000 |

Searches went over the plan's day budget. Three cold performance runs, as the plan asks, cost up to 14 searches each,
so they cannot fit in 30. The total was 14 + 9 + 9 for the three runs, plus 5 + 5 for two playlist plans (the
interop run and the write test). It stayed well under YouTube's daily limit of 100 searches. SH's Claude Desktop
interop run used the same Google Cloud project from his own machine; it is recorded in the interop report.

## 7. Follow-ups

| Follow-up | Requirement | Owner |
|---|---|---|
| Parallel API reads in `find_similar_channels` and `recommend_videos`, then re-measure (#52) | NFR-PERF-2 | SS (services), PK (per-call quota attribution) |
| Write the Google sign-in link to the server log during in-tool write consent | FR-6.2 | PK |
| Timed README walkthrough into Claude Desktop | NFR-QUAL-6 | PK, SS |
