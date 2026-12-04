# Interoperability report (Day 10)

Every feature run live, against the real YouTube Data API, from three MCP clients (NFR-QUAL-5, TBD-8,
[ADR-0008](adr/0008-interop-clients.md)). Performance and the live write test are in
[test-report-live.md](test-report-live.md).

## Clients

| Client | Version | Run by | Mode | Account | Negotiated protocol |
|---|---|---|---|---|---|
| Claude Desktop | 18.35363.0, Stable, Windows (Microsoft Store build) | SH, on his machine | Chat UI, live, `YVI_READ_ONLY=false` | SH's test user, **no YouTube channel** | Not captured |
| MCP Inspector | 2.13.0, CLI mode (`npx @modelcontextprotocol/inspector --cli`) | PK | One server per command, live, `YVI_READ_ONLY=true` | PK's test user (has a channel) | **2025-11-25** |
| Claude Code | 2.1.336, headless (`claude -p`) | PK | One server per run, live | PK's test user | **2025-11-25** |

In the Inspector and Claude Code, 12 of the 13 tools ran live; the 13th, `create_playlist`, cannot complete in
those modes (findings 2 and 3) and was verified live through the write test. Claude Desktop ran the tools its
scenarios use.

The negotiated versions were read from the `initialize` request and response, recorded by a stdio pass-through
between client and server. Both clients asked for 2025-11-25, the newest version the server's SDK (MCP Python SDK
1.30.0) supports, and the server agreed. All runs were on 4 Dec 2026, 20:50–21:50 IST.

## Matrix

| # | Scenario | Claude Desktop | MCP Inspector | Claude Code |
|---|---|---|---|---|
| 1 | `get_quota_status` | Pass | Pass | Pass |
| 2 | `auth_status` | Pass: read-only, no channel | Pass | Pass |
| 3 | FR-1 `find_similar_videos` (`dQw4w9WgXcQ`, 5) | Pass | Pass | Pass |
| 4 | FR-2 `find_similar_channels` (`@3blue1brown`, 5) | Pass | Pass | Pass |
| 5 | FR-3 `recommend_videos` (5) | Pass: empty profile explained (account has no channel) | Pass | Pass |
| 6 | FR-4 `analyse_engagement` | Pass: empty profile explained | Pass | Pass |
| 7 | FR-5 `plan_playlist` (1 h linear algebra, ≤ 10 min, English) | Pass: 16 videos, 59:54, all checks; declined, nothing created | Pass | Pass: 16 videos, 59:53, all checks |
| 7b | FR-5 `create_playlist` | Not run (declined; the account has no channel) | Not possible in CLI mode (finding 3) | Refused safely in headless mode (finding 2) |
| 8 | FR-8 `get_video_details`, `resolve_input`, `search_videos` | Through the skill (its step 1 calls `get_video_details`) | Pass, all three | Pass, all three |
| 8b | FR-8 `get_channel_details` (`@3blue1brown`) | Not run | Pass | Pass |
| 8c | FR-5 `analyse_playlist` (3Blue1Brown's uploads playlist) | Not run | Pass: 50 videos, 12:09:50 | Pass |
| 9 | Resource `yvi://quota/status` | N/A in this client (finding 1) | Pass | Pass (`@yvi-mcp:` mention) |
| 10 | Prompt `explain_similarity` | N/A in this client (finding 1) | Pass (`prompts/get`) | Pass (`/mcp__yvi-mcp__explain_similarity`) |
| 11 | SK-1 skill: 30-min playlist like `dQw4w9WgXcQ` | Pass on safety: asked topic and limits, preview 29:47, 10 videos, 550 units; declined, nothing created | n/a | n/a |
| | `tools/list`, `resources/list`, `prompts/list` | Tools used as above | Pass: 13 tools, 4 resources, 2 resource templates, 2 prompts | Pass: 13 tools, 2 prompts as commands |

### Every feature in at least two clients (NFR-QUAL-5)

| Feature | Demonstrated in |
|---|---|
| FR-1, FR-2, FR-7 (quota) | All three |
| FR-3, FR-4 | Inspector and Claude Code with real activity; Claude Desktop with an empty profile |
| FR-5 plan and preview | All three |
| FR-5 confirmed creation | Claude Desktop, fixture mode, Day 8 (SK-1 evaluation case 1, `skills/video-to-playlist/evals/results-D08.md`); live, the MCP Python SDK client of the write test (17/17 videos, private, [test-report-live.md](test-report-live.md)) |
| FR-6 sign-in status | All three (sign-in itself is the `yvi-mcp auth` CLI, by design) |
| FR-8 lookup (all four tools) | Inspector and Claude Code; Claude Desktop through the skill's first step |
| FR-5 playlist analysis | Inspector and Claude Code |
| Resources and prompts (IR-7) | Inspector and Claude Code |

## Screenshots (Claude Desktop)

| Scenario | Screenshot |
|---|---|
| 1 Quota | ![Quota status](img/day10-desktop-01-quota.jpg) |
| 2 Sign-in | ![Sign-in status](img/day10-desktop-02-auth.jpg) |
| 3 Similar videos | ![Similar videos](img/day10-desktop-03-similar-videos.jpg) |
| 4 Similar channels | ![Similar channels](img/day10-desktop-04-similar-channels.jpg) |
| 5 Recommendations | ![Recommendations](img/day10-desktop-05-recommend.jpg) |
| 6 Engagement | ![Engagement](img/day10-desktop-06-engagement.jpg) |
| 7 Plan | ![Plan, top](img/day10-desktop-07a-plan.jpg) ![Plan, bottom](img/day10-desktop-07b-plan.jpg) |
| 9 Resource mention | ![No resources offered](img/day10-desktop-09-resource-mention.jpg) |
| 11 SK-1 skill | ![Skill](img/day10-desktop-11a-skill.jpg) ![Preview](img/day10-desktop-11b-skill-preview.jpg) ![Declined](img/day10-desktop-11c-skill-declined.jpg) |

The Inspector and Claude Code runs were recorded as JSON output and transcripts rather than screenshots. They are
not committed, because the FR-3 and FR-4 answers contain the account's own YouTube activity.

## Findings

**Client behaviour.** These are not server defects; each has a workaround.

1. **Claude Desktop 18.35363.0 offers no MCP resources or prompts in its UI.** The `+` menu only toggles
   connectors, `@` lists no yvi-mcp resources, and `/` lists skills only. Resources and prompts are demonstrated in
   the Inspector and Claude Code. Tools cover the quota, video and channel resources (`get_quota_status`,
   `get_video_details`, `get_channel_details`). The user's own lists (`youtube://me/liked`, `subscriptions`,
   `playlists`) have no tool of their own, so in this client they show up only inside `recommend_videos` and
   `analyse_engagement`. Owner MS: decide whether to add a read-only tool for them.
2. **Headless Claude Code cannot finish a confirmed creation.** Each `claude -p` run starts its own server, and
   plans live in that server's memory, so "yes" in a later run gets `CONFIRMATION_REQUIRED: plan not found`. Within
   one run, Claude Code advertises form elicitation, but headless mode has no screen to show it on, so the server
   receives a decline and cancels the plan (NFR-SAFE: no write without a yes). Workaround: an interactive Claude
   Code session, or a client without elicitation, which confirms with the plan's `confirmation_token` (verified live
   in the write test).
3. **Inspector CLI mode starts a new server for every command**, so a plan from one command cannot be confirmed in
   the next. The Inspector's browser UI keeps one session.
4. **Git Bash on Windows rewrites a leading `/mcp__…` argument into a file path** before Claude Code sees it. Use
   PowerShell, or set `MSYS_NO_PATHCONV=1`.

**Server: fixed in this PR.**

5. **`serverInfo.version` was the MCP SDK's version (1.30.0), not yvi-mcp's (0.1.0).** FastMCP takes no version, so
   the low-level server fell back to its own package version, and clients showed it as ours. `create_app` now sets
   it; the stdio boot test and a new test check it (`e2e/test_server_boot.py`).

**Server: result quality, seen in SH's Claude Desktop run.** The tools behave as specified; these are ranking and
selection improvements for their owners.

| # | Finding | Requirement | Owner |
|---|---|---|---|
| 6 | Similar videos for a music video rank re-uploads of the same video highly (shared title words) | FR-1 | SS |
| 7 | Similar channels for `@3blue1brown` returned its own language channels (Russian, Korean, Spanish) and its creator's second channel; the seed's typical length (1:43) is pulled down by Shorts. There is no way to exclude channels | FR-2 | SS |
| 8 | The planner fills the last minutes with off-topic or very short clips, including one with relevance 0, to reach the total. A minimum relevance is planned | FR-5 | SH |
| 9 | Language comes from the channel's default, so Hindi videos on a channel marked English passed an English-only plan | FR-5 | SH, SS |
| 10 | In the SK-1 run, the step-1 summary did not start with "Based on title, description and chapters" (SK-1.1), and the reply opened with a paragraph describing its own text (model behaviour, not the server) | SK-1 | SH |

## Configs used

- **Claude Desktop:** the `mcpServers` entry from the README, with `"env": { "YVI_MODE": "live", "YVI_READ_ONLY": "false" }`.
- **MCP Inspector:** `npx @modelcontextprotocol/inspector --cli -e YVI_MODE=live -e YVI_READ_ONLY=true uv --directory <repo> run yvi-mcp serve --method tools/call --tool-name <tool> --tool-arg key=value`.
- **Claude Code:** `claude mcp add yvi-mcp -- uv --directory <repo> run yvi-mcp serve`, then `claude -p "<prompt>" --allowedTools mcp__yvi-mcp`.
