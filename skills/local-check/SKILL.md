---
name: local-check
description: Check that YVI-MCP works on this computer. Builds the project, runs the tests, starts the MCP server over stdio, fetches one video and confirms the server shuts down cleanly, then prints a PASS/FAIL table. Use after cloning, after pulling changes, or when a client cannot connect to the server.
---

# Local check

## When to use

- After cloning the repository or pulling new changes, before connecting Claude Desktop or another client.
- When a client shows the server as failed or disconnected, to find which step breaks.
- To paste a PASS/FAIL table into a gate issue or a bug report.

## Steps

1. Open a terminal in the repository root. `uv` must be installed (`uv --version`).
2. Run the command for the operating system:
   - Windows (PowerShell): `uv run python skills\local-check\scripts\local_check.py --mode fixture`
   - macOS and Linux: `uv run python skills/local-check/scripts/local_check.py --mode fixture`
   - Add `--json` for machine-readable output. Use `--mode live` only with `YVI_API_KEY` set in `.env`; it fetches
     `YVI_LIVE_VIDEO_ID` and costs 2 quota units.
3. Read the table. Each row is one step with PASS, FAIL or SKIP, the seconds it took, and a detail:

   | Step | What it does | PASS means |
   |---|---|---|
   | build | `uv sync --locked` | the locked dependencies are installed |
   | test | `uv run pytest -q` | the whole offline test suite passes |
   | start | runs `uv run yvi-mcp serve` through the MCP stdio client and initializes | the server speaks MCP over stdio |
   | fetch | `get_video_details` for `LA000000001` (fixture) | a tool call returns the right video |
   | stop | closes the session | every server process has ended |

4. The last line is `PASS`, or `FAIL:` with the failed steps. The exit code is 0 or 1.

## Rules

- Fixture mode needs no network or Google account, and uses a throwaway data folder: your cache, quota ledger and
  sign-in are not touched.
- After the first FAIL, the later steps are SKIP. Fix the first failure first.
- The script always shuts the server down, even after a failure. A FAIL on `stop` means a server process was
  left running; end it in Task Manager or with `kill`.
- Live mode reads your real `.env`, cache and quota ledger. Use it once, not in a loop.

## Failure handling

| Failed step | Likely cause | Fix |
|---|---|---|
| build | `uv` missing, or `uv.lock` out of date with `pyproject.toml` | Install uv (Windows: `winget install astral-sh.uv`; macOS: `brew install uv`; Linux: `curl -LsSf https://astral.sh/uv/install.sh \| sh`). Then pull again; never edit `uv.lock` by hand. |
| build | Wrong Python | uv downloads Python 3.12 itself; delete `.venv` and run again. |
| test | A test fails | Run `uv run pytest -q -x` to see the first failure. On a fresh clone this is a bug: report it with the table. |
| start | `yvi-mcp` not found, or the server prints to stdout | Run `uv sync` again. If the detail shows a traceback, run `uv run yvi-mcp serve` by hand to see it. |
| start | Timed out after 60 s | Antivirus scanning the new `.venv` on first start (Windows): run again. |
| fetch | `INVALID_INPUT` or `NOT_FOUND` | The fixture corpus is stale: `uv run python scripts/make_corpus.py --check`. |
| fetch (live) | `AUTH_REQUIRED` or `QUOTA_EXCEEDED` | Check `YVI_API_KEY` in `.env`; quota resets at midnight Pacific time. |
| stop | A process is still running | Note the process IDs from the detail, end them, and report it as a bug. |

## Brain sources

[[local-check]] [[client-setup]] [[runner-lifecycle]]
