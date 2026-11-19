# Design (SE-2)

How the server behaves at runtime. Structure and diagrams are in [`architecture.md`](architecture.md); exact
signatures, defaults and formulas are in [`contracts.md`](contracts.md).

## Module responsibilities

| Module | Owner | Responsibility |
|---|---|---|
| `errors.py` | MS | `ErrorCode` and `YviError` with message and next-step hint (B4) |
| `config.py` | MS | `Settings` from `YVI_*` env and `.env`; loaders for `quota.toml` and `weights.toml` |
| `runtime.py` | MS | `current_call` context variable: tool name, call id, `fresh` flag |
| `logging_setup.py` | MS | JSON logs to stderr (and optional file), secret redaction, id hashing |
| `cli.py` | MS | Root Typer app: `version`, `serve`, and the `auth` / `cache` / `quota` sub-apps |
| `models.py` | PK | Domain models (`Video`, `Channel`, `Playlist`, …) with id validation |
| `parsing/urls.py`, `durations.py` | SS | Reference parsing (FR-8.1–8.3) and ISO 8601 durations |
| `parsing/constraints.py`, `chapters.py`, `languages.py` | SH | Playlist request parsing (FR-5.1–5.2), chapters, language names |
| `providers/base.py` | PK | `ApiCall`, `Transport`, `Clock`, `YouTubeProvider` protocols |
| `providers/api_provider.py` | PK | Builds `ApiCall`s, batches, paginates, maps JSON to models, read-only guard |
| `providers/errors.py` | PK | YouTube reason → `ErrorCode` |
| `providers/fake.py` | PK | In-memory provider for unit tests |
| `transports/live.py` | PK | HTTPS to googleapis.com, timeouts, retries with backoff |
| `transports/quota.py` | PK | Fail fast on exhausted buckets, charge the ledger |
| `transports/caching.py` | PK | Serve and store cached GET responses |
| `transports/fixture.py` | SS | Simulated YouTube API over the synthetic corpus, fault injection |
| `auth/*` | PK | OAuth installed-app flow, token storage, refresh, scopes, auth CLI |
| `quota/*` | PK | Cost table, SQLite ledger, per-tool estimator, budget guard, quota CLI |
| `cache/*` | PK | SQLite cache store with TTLs, cache CLI |
| `services/text.py`, `similarity.py` | SS | Tokeniser, TF-IDF, cosine, scoring components and reasons |
| `services/similar_videos.py`, `similar_channels.py` | SS | FR-1, FR-2 |
| `services/recommendations.py`, `engagement.py` | SS | FR-3, FR-4 |
| `services/lookup.py` | SH | FR-8: resolve references, video/channel details, filtered search |
| `services/playlist_planner.py`, `plan_store.py` | SH | FR-5 planning, knapsack selection, plans and confirmation tokens |
| `services/playlist_creator.py` | SH | The only code that writes to YouTube (NFR-SAFE-1) |
| `services/playlist_analysis.py` | SH | SK-1.3 playlist statistics |
| `services/me.py` | PK | The user's likes, subscriptions and playlists for resources |
| `services/quota_status.py` | MS | `get_quota_status` data |
| `server/app.py` | MS | `YviFastMCP` and `create_app` |
| `server/context.py` | MS | `AppContext` and `build_context` (assembles the transport chain) |
| `server/schemas.py` | MS | Output models for every tool |
| `server/tools.py`, `resources.py`, `prompts.py` | MS | MCP registrations |
| `server/formatting.py` | MS | Markdown tables and summaries |
| `server/runner.py` | MS | `run_tool` lifecycle |

## The `run_tool` lifecycle

Every tool body is `return run_tool(ctx, "<name>", params, service_fn)` (from Day 3). In order:

1. **Validate input.** FastMCP has already checked types and ranges from the JSON Schema; failures come back as
   `INVALID_INPUT: <field>: <problem>` (NFR-SEC-3, IR-9). Services also reject malformed references before any
   API call (FR-8.3).
2. **Estimate.** `estimator.estimate(tool_name, params)` gives an upper bound per bucket (B7 table).
3. **Guard.** `guard.require(estimate)` raises `QUOTA_BUDGET_INSUFFICIENT` if any bucket would go below its
   reserve. No API call has happened yet (FR-7.3, TQ-6).
4. **Set context.** `current_call` gets the tool name, a fresh `call_id` and the `fresh` flag, so the transports
   can attribute every request.
5. **Run** the service function, timing it.
6. **Account.** Fill `result.quota` from the ledger rows with this `call_id`.
7. **Log** one `tool_call` JSON event.
8. **Convert errors.** A `YviError` becomes a tool error whose text is exactly `str(err)`; anything else becomes
   `UPSTREAM_ERROR: Unexpected internal error (ref <call_id>)` and the stack trace goes only to the log.

## Error handling

- One exception type, `YviError(code, message, hint, details, api_reason)`, with twelve codes (B4).
- Text shown to users: `"<CODE>: <message> Next step: <hint>"` (IR-4). Every raise supplies a hint.
- YouTube errors are mapped once, in `providers/errors.py`, from the API's `reason`; the original reason is kept
  for logs (IR-12).
- Tool errors are results with `isError=true`, never JSON-RPC protocol errors, so the AI client can fix its call
  (IR-9). `YviFastMCP.call_tool` removes the SDK's "Error executing tool" prefix so the text starts with the code.
- Partial failures are reported per item (`ItemError`) instead of failing the whole call (FR-8.5, FR-5.12).
- Personal-data features degrade with a warning when one source fails (NFR-QUAL-3).

## Logging

JSON lines on **stderr only** (stdout belongs to MCP, IR-19), plus `YVI_LOG_FILE` if set. One event per tool call
with: `ts`, `level`, `event`, `tool`, `call_id`, `duration_ms`, `cache_hit`, `quota_units`, `quota_search`,
`error_code` (NFR-QUAL-7). A redaction filter masks access tokens, API keys, refresh tokens, bearer headers and
`key=` parameters; the authorised user's channel id is logged only as a 12-character hash (NFR-SEC-5).

## Configuration and modes

- All settings come from `YVI_*` environment variables or a git-ignored `.env` (B3). Blank values mean "default".
- **Live mode** (`YVI_MODE=live`, default) calls `www.googleapis.com`; public reads use `YVI_API_KEY`, personal reads
  and writes use the OAuth token.
- **Fixture mode** (`YVI_MODE=fixture`) swaps the bottom of the transport chain for `FixtureTransport`, a simulated
  YouTube API over the synthetic corpus in `data/corpus.json`. Everything above the transport (provider, cache,
  ledger, guard, services, tools) runs unchanged, so fixture tests exercise the real code paths.
- **Read-only** (`YVI_READ_ONLY`) is on by default in fixture mode and in CI; insert methods then fail before any
  request (NFR-SAFE-5).
- Quota model (`buckets` or `units`) and budgets come from `quota.toml`, overridable per bucket (ADR-0009).

## How fixture mode works

1. `scripts/make_corpus.py` generates `corpus.json` deterministically (seed 42): six topics, edge-case videos and
   three "me" profiles, all stored in the real API's JSON shape (ADR-0010).
2. `FixtureTransport.send(call)` answers each `ApiCall` from the corpus: id lookups, paging with `pageToken`, a
   scored `search.list` simulation and in-memory inserts.
3. `YVI_FIXTURE_USER` picks the "me" profile (`default`, `empty`, `nochannel`); `YVI_FIXTURE_AUTH` simulates the
   sign-in state (`ok`, `none`, `expired`, `readonly`).
4. `YVI_FAIL` injects API errors (e.g. `search.list=quotaExceeded`) in the real error-body shape, so negative paths
   are tested end to end without spending quota (TQ-4, TQ-5).
