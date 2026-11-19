# ADR-0010: Synthetic fixtures

## Status

Accepted, 2026-11-19. Closes the test-data question for CON-9 and NFR-SEC-5.

## Context

Every feature needs repeatable tests that run on each pull request, on three operating systems, without spending
quota. The live API cannot serve that: searches are limited to about 100 calls a day, results change from day to day,
and live tests need a key and a signed-in account. The repository must also hold no real user data and no stored API
responses (NFR-SEC-5), and cached API data may be kept for at most 30 days (CON-9).

## Decision

- Build a synthetic corpus with `scripts/make_corpus.py`, generated deterministically with `random.Random(42)` into
  `src/yvi_mcp/data/corpus.json`. `make_corpus.py --check` regenerates it in CI and fails if it differs.
- The corpus covers seven topics with fixed id prefixes, edge-case videos with fixed ids (private, deleted, live,
  upcoming, no tags, prompt injection, not embeddable, very long, Shorts) and synthetic "me" profiles (`default`,
  `empty`, `nochannel`).
- `FixtureTransport` answers every provider method from the corpus with JSON shaped exactly like the real API,
  including a simulated `search.list` and in-memory inserts.
- `YVI_MODE=fixture` is the mode for development, unit, integration, e2e, security and performance tests. Live tests
  are marked `live`, run only in `live.yml`, and stay within a small budget.

## Consequences

- Tests are fast, repeatable and free, and the planner tests are always feasible because each topic has enough videos.
- No real data or recorded responses enter the repository.
- The simulation can drift from real API behaviour; the live tests and the Day 10 live verification catch that.
- Changing the corpus means changing the generator, never editing `corpus.json` by hand.

## Brain sources

[[youtube-api-methods]] [[youtube-quota-model]]
