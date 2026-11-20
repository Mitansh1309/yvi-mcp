# ADR-0011: Layered transport chain

## Status

Accepted, 2026-11-20.

## Context

Every YouTube request needs the same cross-cutting behaviour: serve from cache when possible (FR-7.8), fail fast on
an exhausted quota bucket and charge the ledger (FR-7.1, FR-7.5), attach the API key or OAuth token, retry
transient failures (IR-18), and in tests, answer from a simulated API instead of the network (CON-8, TQ-5). Putting
this logic in each service, or in the provider, would duplicate it and make fixture mode a separate code path.

## Decision

Every request is an `ApiCall` passed down a chain of objects that all implement `Transport.send(call) -> dict`:

```
ApiYouTubeProvider → CachingTransport → QuotaTrackingTransport → LiveTransport | FixtureTransport
```

- **Provider** builds the call and maps JSON to models; it knows nothing about caching, quota or HTTP.
- **Caching** answers GET hits without going further, so a hit costs no quota and is recorded with cost 0. Until
  Day 5 it is a `PassThroughCache`.
- **QuotaTracking** fails fast on exhausted buckets and charges the ledger for every request that reached YouTube.
- **Live** speaks HTTPS with timeouts and retries; **Fixture** answers from the synthetic corpus.
- `server/context.py: build_context(settings)` is the only place the chain is assembled; it picks the base by
  `YVI_MODE` and accepts an injected base transport for tests.
- `runtime.current_call` (set by the runner) lets the caching and quota layers attribute rows to the tool call.

## Consequences

- Caching, quota and auth behaviour is identical in live and fixture mode, so fixture tests exercise the real
  layers; only the bottom of the chain differs.
- Each layer is unit-tested alone with a stub inner transport.
- Order matters: caching sits above quota so hits are free; quota sits above live so retries inside the live
  transport count as one charged request (the ledger records what we asked for, not each HTTP attempt).
- Adding behaviour later (e.g. an auth-checking layer in fixture mode, Day 4) means adding one more `Transport`.

## Brain sources

[[runner-lifecycle]] [[youtube-quota-model]]
