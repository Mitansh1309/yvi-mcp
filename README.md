# YVI-MCP — YouTube Video Intelligence MCP Server

YVI-MCP is a Model Context Protocol (MCP) server that lets an AI client such as Claude Desktop discover,
analyse and curate YouTube videos for an authorised user, using only the official YouTube Data API v3.
It finds similar videos and channels, recommends videos from the user's own likes, subscriptions and
playlists, analyses engagement over time, and builds constraint-satisfying playlists ("two hours of linear
algebra, no video over 20 minutes") that are created in the user's account only after explicit confirmation.
Ranking uses objective, explainable metadata rather than engagement signals.

Requirements are in [`docs/srs/`](docs/srs/), contracts in [`docs/contracts.md`](docs/contracts.md) and the
schedule in [`docs/development-plan.md`](docs/development-plan.md).

The full setup guide (Google Cloud, sign-in, live mode) arrives on Day 10. Fixture mode below needs no
credentials at all.

## Run in fixture mode

Fixture mode runs every tool against a simulated YouTube API built from a synthetic corpus
(`src/yvi_mcp/data/corpus.json`): no API key, no Google account, no quota used.

Prerequisites: [uv](https://docs.astral.sh/uv/) and, for MCP Inspector, Node.js 20+.

```bash
git clone https://github.com/Mitansh1309/yvi-mcp.git
cd yvi-mcp
uv sync
uv run pytest -q                       # everything should pass
YVI_MODE=fixture uv run yvi-mcp serve  # MCP over stdio; logs go to stderr
```

On Windows PowerShell, set the variable first: `$env:YVI_MODE="fixture"; uv run yvi-mcp serve`. Or copy
`.env.example` to `.env` and set `YVI_MODE=fixture` there.

Try these in a client: `LA000000001` (a video), `@la_channel1` (a channel), searches such as
"linear algebra" or "pasta". Edge cases: `PRIVATE0001`, `LIVENOW0001`, `NOTAGS00001`.

## Connect to a client

**MCP Inspector** (shows raw schemas and structured results):

```bash
npx @modelcontextprotocol/inspector -e YVI_MODE=fixture -- uv --directory /ABSOLUTE/PATH/yvi-mcp run yvi-mcp serve
```

Open the printed URL, click **Connect**, then **Tools → List Tools**.

**Claude Desktop**: edit `claude_desktop_config.json` (macOS `~/Library/Application Support/Claude/`, Windows
`%APPDATA%\Claude\`), then restart Claude Desktop:

```json
{
  "mcpServers": {
    "yvi-mcp": {
      "command": "uv",
      "args": ["--directory", "/ABSOLUTE/PATH/yvi-mcp", "run", "yvi-mcp", "serve"],
      "env": { "YVI_MODE": "fixture", "YVI_READ_ONLY": "false" }
    }
  }
}
```

On Windows use the full path to `uv.exe` as `command` (find it with `where uv`, usually
`C:\\Users\\<you>\\.local\\bin\\uv.exe`) and escape backslashes in every path. Logs are in
`~/Library/Logs/Claude/` (macOS) or `%APPDATA%\Claude\logs\` (Windows). Then ask, for example,
"Get details for LA000000001".

**Claude Code**:

```bash
claude mcp add yvi-mcp -e YVI_MODE=fixture -- uv --directory /ABSOLUTE/PATH/yvi-mcp run yvi-mcp serve
```

## Tools so far

| Tool | What it does | Quota (upper bound) |
|---|---|---|
| `resolve_input` | URL, @handle or ID → canonical ID and link | 1 unit (1 search for `/c/` URLs) |
| `get_video_details` | Metadata, chapters and per-item errors for 1–50 videos | ⌈n/50⌉ + 1 units |
| `get_channel_details` | Channel metadata and recent uploads | 3 + ⌈uploads/50⌉ units |
| `search_videos` | Keyword search with length, language and date filters | 1 search + 2 units |
| `get_quota_status` | Used, remaining and reserved quota, reset time | free |

Team: Mitansh Shringi · Parth Kapoor · Shaurya Singh · Shrivathsan (IIIT Bangalore).
