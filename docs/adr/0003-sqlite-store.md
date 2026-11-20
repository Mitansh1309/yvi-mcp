# ADR-0003: SQLite for the cache and quota ledger

## Status

Accepted, 2026-11-20. Resolves TBD-3.

## Context

The server keeps two kinds of local state besides tokens: a response cache with time-to-live per entry (FR-7.7,
CON-9) and a quota ledger with one row per API request, queried by day, bucket and tool call (FR-7.1, FR-7.6). Both
must live outside the repository (IR-15), survive restarts (quota is per day, not per process), work on Windows,
macOS and Linux without installing anything (NFR-QUAL-4), and be easy to purge for one user (FR-6.5, NFR-SEC-6).
The alternatives were JSON files, a key-value library, or SQLite.

## Decision

- Use **SQLite through the standard-library `sqlite3` module**, in one file `YVI_DATA_DIR/yvi.sqlite3`
  (default `platformdirs.user_data_dir("yvi-mcp")`).
- Tables `ledger`, `bucket_state` (B7) and `cache` (Day 5) share the file. `quota.ledger.connect()` opens it with
  **WAL** journaling and a 5 s busy timeout, so a CLI command (`yvi-mcp quota status`) can read while the server
  writes.
- Writes go through a lock in the owning object; the connection allows use from FastMCP's worker threads.
- The quota day is computed from an injected `Clock` in `America/Los_Angeles` (`zoneinfo`). Windows has no system
  time-zone database, so the `tzdata` package is a Windows-only dependency.

## Consequences

- No new runtime dependency and no server process; the file is created on first use.
- Aggregations the tools need (usage per bucket per day, totals per `call_id`, top five calls) are single SQL
  queries, and tests run against a temporary directory per test.
- `auth logout` and `cache clear` can delete rows with one statement each.
- Concurrent use by two server processes on the same data directory works but serialises writes; acceptable for a
  single-user tool.
- Corrupting or deleting the file only loses cache and today's usage record; YouTube remains the source of truth.

## Brain sources

[[youtube-quota-model]] [[0009-quota-model]]
