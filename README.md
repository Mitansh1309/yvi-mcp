# YVI-MCP — YouTube Video Intelligence MCP Server

[![ci](https://github.com/Mitansh1309/yvi-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/Mitansh1309/yvi-mcp/actions/workflows/ci.yml)
[![live](https://github.com/Mitansh1309/yvi-mcp/actions/workflows/live.yml/badge.svg)](https://github.com/Mitansh1309/yvi-mcp/actions/workflows/live.yml)
![python](https://img.shields.io/badge/python-3.12-blue)
![license](https://img.shields.io/badge/license-MIT-green)

YVI-MCP is a [Model Context Protocol](https://modelcontextprotocol.io) server. It lets an AI client such as Claude
Desktop discover, analyse and curate YouTube videos for a signed-in user, using only the official YouTube Data API
v3. It finds similar videos and channels, recommends videos from your own likes, subscriptions and playlists,
analyses your engagement over time, and builds playlists that meet your constraints ("two hours of linear algebra,
no video over 20 minutes"). A playlist is created in your account only after you explicitly confirm it. Ranking
uses objective, explainable metadata, and every result says why it was chosen.

## Features

| Tool | What it does | Quota (upper bound) |
|---|---|---|
| `resolve_input` | URL, @handle or ID → canonical ID and link | 1 unit (+1 search for `/c/` URLs) |
| `get_video_details` | Metadata, chapters and per-item errors for 1–50 videos | ⌈n/50⌉ + 1 units |
| `get_channel_details` | Channel metadata and recent uploads | 3 + ⌈uploads/50⌉ units |
| `search_videos` | Keyword search with length, language and date filters | 1 search + 2 units |
| `find_similar_videos` | Videos similar to one video, each with its reasons (FR-1) | 3 searches + 10 units |
| `find_similar_channels` | Channels similar to one channel (FR-2) | 3 searches + 60 units |
| `recommend_videos` | Recommendations from your likes, subscriptions and playlists (FR-3) | 3 searches + 40 units |
| `analyse_engagement` | Your top channels, categories, trends and video lengths (FR-4) | 50 units |
| `plan_playlist` | A playlist plan from a plain-language request, previewed, nothing created (FR-5) | 5 searches + 20 units |
| `analyse_playlist` | Totals, channels, categories and constraint checks for a plan or playlist | 3 units |
| `create_playlist` | Creates the confirmed plan as a **private** playlist (the only write) | 50 + 50 per video |
| `get_quota_status` | Used, remaining and reserved quota, and the reset time | free |
| `auth_status` | Whether you are signed in, with which permissions | free |

Resources: `youtube://video/{id}`, `youtube://channel/{id}`, `youtube://me/liked`, `youtube://me/subscriptions`,
`youtube://me/playlists`, `yvi://quota/status`. Prompts: `build_playlist`, `explain_similarity`. Every input,
output and error code is in the [tool reference](docs/tool-reference.md).

## Prerequisites

- [uv](https://docs.astral.sh/uv/getting-started/installation/) (it installs Python 3.12 for you)
- Git
- An MCP client: [Claude Desktop](https://claude.ai/download), [MCP Inspector](https://modelcontextprotocol.io/docs/tools/inspector)
  (needs Node.js 20+) or Claude Code
- For live mode only: a Google account added as a test user on the team's Google Cloud project (see below)

## Install

```bash
git clone https://github.com/Mitansh1309/yvi-mcp.git
cd yvi-mcp
uv sync
uv run pytest -q          # optional: every test should pass, offline, in about two minutes
```

## Quick start without credentials (fixture mode)

Fixture mode runs every tool against a simulated YouTube API built from a synthetic corpus
(`src/yvi_mcp/data/corpus.json`). It needs no API key, no Google account and uses no quota. Start here.

```bash
cp .env.example .env      # Windows PowerShell: Copy-Item .env.example .env
```

Set `YVI_MODE=fixture` in `.env`, then connect a client (next section). Try "Get details for LA000000001",
"What's on @la_channel1?", "Find videos similar to LA000000001" or "Plan 1 hour of linear algebra". Edge cases:
`PRIVATE0001` (private), `LIVENOW0001` (live stream), `NOTAGS00001` (no tags). Fixture mode is read-only by default;
set `YVI_READ_ONLY=false` to try `create_playlist` against the simulator.

## Connect a client

Every client starts the server itself over stdio with `uv --directory <repo> run yvi-mcp serve`. Replace
`/ABSOLUTE/PATH/yvi-mcp` with the folder you cloned. The server reads `.env` from that folder, so the mode and
credentials there apply to every client.

**Claude Desktop.** Open Settings → Developer → Edit Config (the file is `claude_desktop_config.json` in
`~/Library/Application Support/Claude/` on macOS or `%APPDATA%\Claude\` on Windows), add the server, and restart
Claude Desktop:

```json
{
  "mcpServers": {
    "yvi-mcp": {
      "command": "uv",
      "args": ["--directory", "/ABSOLUTE/PATH/yvi-mcp", "run", "yvi-mcp", "serve"]
    }
  }
}
```

On Windows, use the full path to `uv.exe` as `command` (find it with `where uv`, usually
`C:\\Users\\<you>\\.local\\bin\\uv.exe`) and double every backslash in paths. Start a new chat and ask, for
example, "Get details for LA000000001".

**MCP Inspector** (shows raw schemas and structured results):

```bash
npx @modelcontextprotocol/inspector uv --directory /ABSOLUTE/PATH/yvi-mcp run yvi-mcp serve
```

Open the printed URL, click **Connect**, then **Tools → List Tools**.

**Claude Code:**

```bash
claude mcp add yvi-mcp -- uv --directory /ABSOLUTE/PATH/yvi-mcp run yvi-mcp serve
```

Check it with `claude mcp list`, then ask for a tool in a session.

Results per client are in the [interoperability report](docs/interop-report.md).

## Live mode: Google Cloud setup

Live mode uses the real YouTube API. The team shares **one** Google Cloud project (CON-2); a project owner does
steps 1–5 once, and each new user only needs step 4 and the two files.

1. In the [Google Cloud console](https://console.cloud.google.com/), select the team project.
2. **APIs & Services → Library**: enable **YouTube Data API v3**.
3. **APIs & Services → Credentials → Create credentials → API key**. Restrict it to YouTube Data API v3. This key
   is used for public reads.
4. **OAuth consent screen**: user type External, publishing status **Testing**. Add each user's Google account under
   **Test users** (only test users can sign in), and the scopes `youtube.readonly` and `youtube`.
5. **Credentials → Create credentials → OAuth client ID**, application type **Desktop app**. Download the JSON
   (`client_secret_*.json`) and keep it **outside** the repository.

Google's own guide: [YouTube Data API — Getting started](https://developers.google.com/youtube/v3/getting-started).
Background: [ADR-0009](docs/adr/0009-quota-model.md) (quota), `brain/resources/oauth-testing-mode.md` (Testing mode).

Then edit `.env`:

```dotenv
YVI_MODE=live
YVI_API_KEY=<the API key>
YVI_CLIENT_SECRETS=/ABSOLUTE/PATH/client_secret_XXXX.json
```

Never commit `.env`, the key or the JSON; they are git-ignored, and CI scans every PR for secrets.

## Sign in

Public tools work with the API key alone. Personal tools (`recommend_videos`, `analyse_engagement`, the
`youtube://me/...` resources) need you to sign in:

```bash
uv run yvi-mcp auth login            # read-only access (youtube.readonly)
uv run yvi-mcp auth status           # who is signed in, which scopes; never prints tokens
```

A browser opens for Google's consent screen. Write access is asked for separately, only when you first create a
playlist (or ahead of time with `uv run yvi-mcp auth login --write`). Because the consent screen is in Testing
mode, Google expires the sign-in after **7 days**; run `auth login` again when a tool says `AUTH_REQUIRED`.

```bash
uv run yvi-mcp auth logout           # revoke with Google, delete the token, purge your cached personal data
```

## Quota

YouTube gives the project 10,000 units and 100 searches a day, reset at midnight Pacific Time (13:30 IST). A
search costs 1 from the search bucket; most reads cost 1 unit; creating a playlist costs 50 units plus 50 per
video. Before every tool runs, the server estimates its cost and refuses with `QUOTA_BUDGET_INSUFFICIENT` if that
would eat into the 10% safety reserve. Nothing is sent in that case. Cached answers cost nothing.

```bash
uv run yvi-mcp quota status          # used, remaining and reserved today (same as the get_quota_status tool)
```

Set lower personal budgets with `YVI_BUDGET_UNITS` and `YVI_BUDGET_SEARCH` in `.env`. All settings are listed in
[`.env.example`](.env.example).

## Privacy and data retention

- **Private by default.** Playlists are created private unless you choose otherwise at confirmation.
- **Nothing is written without your yes.** `plan_playlist` only previews; `create_playlist` needs your explicit
  confirmation in the chat or a one-time confirmation token, and refuses otherwise.
- **What is stored, where.** Responses are cached in SQLite in your data directory (`YVI_DATA_DIR`; default
  `%LOCALAPPDATA%\yvi-mcp` on Windows, `~/Library/Application Support/yvi-mcp` on macOS, `~/.local/share/yvi-mcp`
  on Linux). Public data is kept 6 hours (searches) to 7 days (categories); your personal data (likes,
  subscriptions, playlists) only 15 minutes. Nothing is kept longer than 30 days (CON-9).
- **Tokens** are kept in the OS keychain (Windows Credential Manager, macOS Keychain, Linux Secret Service), or
  an encrypted owner-only file if no keychain is available ([ADR-0002](docs/adr/0002-token-storage.md)).
- **Deleting your data:** `uv run yvi-mcp auth logout` removes the token and your personal cache;
  `uv run yvi-mcp cache clear` empties the whole cache (`--user-only` for personal data only).
- **No telemetry.** The server only talks to `www.googleapis.com` and Google's sign-in endpoints.

## Troubleshooting

| Symptom | Fix |
|---|---|
| The client shows no tools or "server disconnected" | Run `uv run yvi-mcp serve` in a terminal: it should print nothing and wait. Check the path in the client config (on Windows: full path to `uv.exe`, doubled backslashes), then read the client's MCP log (Claude Desktop: `~/Library/Logs/Claude/` or `%APPDATA%\Claude\logs\`). |
| `AUTH_REQUIRED` | Run `uv run yvi-mcp auth login`. Testing-mode sign-ins expire after 7 days. |
| "Access blocked: app has not completed verification" | Your Google account is not a test user. Ask a project owner to add it (setup step 4). |
| `redirect_uri_mismatch` during sign-in | The OAuth client is not of type **Desktop app**. Create one (setup step 5). |
| `INSUFFICIENT_SCOPE` when creating a playlist | Run `uv run yvi-mcp auth login --write`, or accept the write consent when asked. |
| `CHANNEL_REQUIRED` | The account has no YouTube channel. Create one at <https://www.youtube.com/create_channel>; the plan stays valid until it expires. |
| `QUOTA_BUDGET_INSUFFICIENT` | The request would exceed today's budget. Ask for fewer results, wait for the reset (13:30 IST), or use fixture mode. |
| `QUOTA_EXCEEDED` | YouTube's daily quota is used up. Wait for the reset; `uv run yvi-mcp quota status` shows the time. |
| `RATE_LIMITED` | YouTube is throttling requests. Wait a minute and try again. |
| `NOT_FOUND` | The video or channel is private, deleted or the link is wrong. |
| `create_playlist` refused in fixture mode | Fixture mode is read-only by default; set `YVI_READ_ONLY=false`. |

## Documentation

- [User guide](docs/user-guide.md): example conversations, confirmation, privacy, quota in plain words
- [Skills](docs/skills.md): installing `video-to-playlist` and the engineering skills
- [Tool reference](docs/tool-reference.md): every tool, resource and prompt (generated)
- [Architecture](docs/architecture.md) and [design](docs/design.md); [ADRs](docs/adr/)
- [Security](docs/security.md), [test plan](docs/test-plan.md), [traceability matrix](docs/traceability.md)
- Requirements: [`docs/srs/`](docs/srs/); contracts: [`docs/contracts.md`](docs/contracts.md)

## Development

```bash
uv run ruff check . && uv run ruff format .
uv run pytest -q
uv run python scripts/day_gate.py --day N      # every gate check
uv run python skills/local-check/scripts/local_check.py --mode fixture   # build, test, start, fetch: PASS/FAIL
```

Contribution rules are in [AGENTS.md](AGENTS.md) and the [development plan](docs/development-plan.md).

Team: Mitansh Shringi · Parth Kapoor · Shaurya Singh · Shrivathsan (IIIT Bangalore). MIT licence.
