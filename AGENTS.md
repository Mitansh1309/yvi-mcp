# AGENTS.md

Rules for AI coding assistants working in this repository.

## Project

YVI-MCP (YouTube Video Intelligence) is a Python 3.12 MCP server, built on the MCP Python SDK v1 (FastMCP), that gives an
AI assistant tools to look up YouTube videos and channels, find similar videos and channels, recommend videos from the
user's own activity, analyse engagement, and plan and create playlists from a plain-language request, with quota
tracking, caching and a confirmation step before anything is written. Requirements are in `docs/srs/`; the fixed
contracts are in `docs/contracts.md`.

## Commands

```bash
uv sync                                    # install dependencies
uv run pytest -q                           # tests
uv run ruff check . && uv run ruff format . # lint and format
uv run python scripts/day_gate.py --day N  # day gate
```

## Rules

1. Follow `docs/contracts.md` exactly. Do not rename, move or change any signature, field, file path, error code, env var
   or default defined there. If something seems wrong, stop and tell the human.
2. Only create or edit the files named in the task, plus tests and test data it lists.
3. Add only the dependencies the task lists (use `uv add`, or `uv add --dev` for test tools).
4. Mark every test with `@pytest.mark.req("<SRS ID>")` for each requirement it verifies.
5. Never print, log or commit secrets, tokens, API keys or `client_secret` files.
6. Code must never call YouTube write methods except inside `services/playlist_creator.py`.
7. Before saying you are done, run and pass `uv run ruff check . && uv run ruff format . && uv run pytest -q` and, if the
   task says so, the extra commands in "Done when".
8. Make small commits using the commit messages listed in the task.

Write to YouTube only in `services/playlist_creator.py`.

Use fixture mode for development: set `YVI_MODE=fixture` in `.env`.

Record significant AI sessions as `ai-session` notes in `brain/` (template: `brain/templates/note.md`).

## Branch and commit format

- Branch: `dNN/<code>-<slug>`, for example `d04/ss-similar-videos`.
- Commits: Conventional Commits with requirement IDs, for example `feat(similarity): score candidates [FR-1.3]`.
  Types: `feat`, `fix`, `test`, `docs`, `chore`, `ci`, `refactor`.

## Where things live

| Path | What |
|------|------|
| `src/yvi_mcp/` | `errors.py`, `config.py`, `models.py`, `runtime.py`, `cli.py`, `logging_setup.py` |
| `src/yvi_mcp/data/` | `quota.toml`, `weights.toml`, `stopwords.txt`, `corpus.json` |
| `src/yvi_mcp/parsing/` | `urls.py`, `durations.py`, `constraints.py`, `chapters.py`, `languages.py` |
| `src/yvi_mcp/providers/` | `base.py`, `api_provider.py`, `errors.py`, `fake.py` |
| `src/yvi_mcp/transports/` | `live.py`, `quota.py`, `caching.py`, `fixture.py` |
| `src/yvi_mcp/auth/` | `oauth.py`, `token_store.py`, `manager.py`, `cli.py` |
| `src/yvi_mcp/quota/` | `costs.py`, `ledger.py`, `estimator.py`, `guard.py`, `cli.py` |
| `src/yvi_mcp/cache/` | `store.py`, `cli.py` |
| `src/yvi_mcp/services/` | feature logic: text, similarity, similar videos/channels, recommendations, engagement, lookup, playlists, plan store, me, quota status |
| `src/yvi_mcp/server/` | `app.py`, `context.py`, `schemas.py`, `tools.py`, `resources.py`, `prompts.py`, `formatting.py`, `runner.py` |
| `skills/` | `video-to-playlist/`, `local-check/`, `brain-ingest/`, `brain-refine/`, `brain-query/` |
| `brain/` | `index.md`, `log.md`, `templates/`, `inbox/`, `projects/`, `areas/`, `resources/`, `archive/` |
| `docs/` | `srs/`, `adr/`, `daily/`, contracts, architecture, design, plans, test and user docs |
| `scripts/` | day gate, validators, corpus, generators, checks |
| `tests/` | `unit/`, `integration/`, `e2e/`, `security/`, `perf/`, `live/`, `data/` |
