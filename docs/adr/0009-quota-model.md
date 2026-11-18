# ADR-0009: Quota model

## Status

Accepted, 2026-11-19. Resolves TBD-9.

## Context

The YouTube Data API charges every request against the project's daily quota. The project brief describes a single
pool of 10,000 units per day in which `search.list` costs 100 units. Google's documentation as of November 2026
describes separate buckets: `search.list` and `videos.insert` each get 100 calls per day, and all other methods share
10,000 units per day (SRS CON-3). The two models give very different answers to "can we afford this search?", and
the budget guard (FR-7.3, TQ-6) must refuse over-budget work before any call is made, so the server has to know which
model applies.

**Console evidence (Day 1):** the team project's *APIs & Services → YouTube Data API v3 → Quotas & System Limits*
page (checked 2026-11-18) shows separate per-day quotas:

| Quota | Value |
|---|---|
| Queries per day | 10,000 |
| Search Queries per day | 100 |
| Video Uploads per day | 100 |
| Video Batch Get Stats Queries per day | 10,000 |
| Queries per minute / per minute per user | 1,800,000 / 180,000 |
| Search Queries per minute | 100 |

So `search.list` has its own bucket of 100 calls per day, as Google's documentation says, and does not draw 100 units
from the 10,000. Screenshot: [`docs/img/day01-quota-console.png`](../img/day01-quota-console.png).

## Decision

- Support **both** models in `src/yvi_mcp/data/quota.toml`: `model = "buckets"` or `model = "units"`, with costs per
  method in the same file (AS-3: costs are configuration, not code).
- Default to **`buckets`**, matching Google's current documentation and the Console.
- `YVI_QUOTA_MODEL` overrides the file, so tests and demos can run under the brief's `units` model.
- In the `buckets` model, `search.list` charges 1 to bucket `search`; everything else charges its cost to `units`.
  In the `units` model, everything charges `units` and `search.list` costs 100.
- A 10% safety reserve is kept back from each bucket (FR-7.3).

## Consequences

- The ledger, estimator and guard work per bucket; `get_quota_status` reports each bucket separately (FR-7.6).
- Planning with up to 5 searches is affordable under `buckets` (5 of 100 calls) but costs 500 of 10,000 units under
  `units`; the estimator converts searches to units in that model.
- If Google changes the model again, only `quota.toml` and this ADR change.
- Live tests stay small either way (NFR-BR-2: 5 searches, 500 units per run).

## Brain sources

[[youtube-quota-model]]
