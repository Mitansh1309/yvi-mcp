---
title: Response cache policy in YVI-MCP
type: howto
date: 2026-11-26
author: PK
tags: [cache, quota, sqlite, privacy, youtube-policy]
requirements: [FR-7.7, FR-7.8, CON-9, NFR-PERF-1, FR-6.5, NFR-SEC-6, IR-5]
sources: ["https://developers.google.com/youtube/terms/developer-policies", "docs/contracts.md"]
---
## Summary
- **Where:** a `cache` table in the same `yvi.sqlite3` file as the quota ledger (ADR-0003); `CacheStore` shares the ledger's connection inside the server.
- **Chain:** `ApiYouTubeProvider(CachingTransport(QuotaTrackingTransport(base)))`. The cache sits *above* quota tracking, so a hit never reaches the quota layer and costs 0 units (FR-7.8). Each hit is still written to the ledger as `outcome=cache_hit, cost=0, cache_hit=1`, so `get_quota_status` and `ToolResult.quota.cache_hits` can count it.
- **Lifetimes (FR-7.7):** `videos.list`, `channels.list`, `playlistItems.list` 24 h; `search.list` 6 h; `videoCategories.list` 7 days; any per-user read (`mine=`, `myRating=`) 15 min. Every lifetime is capped at 30 days (CON-9), including explicit TTLs passed to `put()`.
- **Keys:** `sha256(api_method + json.dumps(sorted params) + "user"|"public")`. The API key and access token are added by `LiveTransport` and never appear in `ApiCall.params`; `make_key` also drops `key` / `access_token` defensively (FR-7.7).
- **What is never cached:** POST calls (playlist writes) and errors.
- **`fresh=true`** on a read tool skips the cache read but stores the new response.
- **Deleting data (NFR-SEC-6):** `yvi-mcp cache clear` empties the cache and prints the row count; `--user-only` removes only personal rows. `auth logout` purges personal rows. Expired rows are deleted when read, or with `purge_expired()`.

## Key facts
- Stored times are UTC ISO strings, so SQL text comparison (`expires_at <= now`) is correct even if the clock is not in UTC.
- A cache hit is served even when the quota bucket is exhausted: exhaustion only blocks requests that would reach YouTube.
- NFR-SEC-6's "purge within 24 h after a revocation is detected": a revocation shows up as `AUTH_REQUIRED` on the next user-scoped call (refresh refused, or a 401), and the per-user rows are deleted at once: by `CachingTransport` when an API call is refused, and by the token manager's `on_auth_refused` hook when a tool checks the sign-in first (defect 24). The 15-minute lifetime alone was not enough: it stops rows being served, but expired rows stay on disk until read again (found in the Day 11 security review, [[security-review]]).
- Cached reads answer well under the 1 s p95 target (NFR-PERF-1); see `tests/integration/test_caching_transport.py`.

## Related
[[oauth-flow]] [[0003-sqlite-store]] [[0011-transport-chain]] [[youtube-quota-model]]
