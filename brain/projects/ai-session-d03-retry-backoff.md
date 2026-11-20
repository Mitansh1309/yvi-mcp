---
title: "AI session: Day 3 retries, backoff and quota accounting"
type: ai-session
date: 2026-11-20
author: PK
tags: [ai-session, http, retries, quota]
requirements: [IR-17, IR-18, FR-7.1, FR-7.3, FR-7.5, TQ-6]
sources: ["https://developers.google.com/youtube/v3/docs/errors"]
---
## Summary
- **Goal:** build `LiveTransport`, the quota ledger, estimator, guard and `QuotaTrackingTransport` with an AI coding assistant (Claude Code), coding against `docs/contracts.md` B6/B7.
- **Retry design:** at most 3 retries (4 attempts) for HTTP 5xx, 429, `backendError`, rate limits, timeouts and connection errors. Waits are `0.5 s × 2^n + up to 0.25 s` jitter: 0.5, 1, 2 s plus jitter. `quotaExceeded` is never retried, because every retry would cost quota and cannot succeed until the reset.
- **Testability:** `sleep` and the random source are injected, so tests assert the exact waits (`[0.5, 1.0, 2.0]`) without sleeping; `respx` fakes HTTP so no test touches the network.
- **What failed first:** every ledger test failed on Windows with `ZoneInfoNotFoundError: America/Los_Angeles`; Windows has no IANA time-zone database. Fixed by adding `tzdata` as a Windows-only dependency (ADR-0003).
- **Design choices made in the session:** failed requests are charged only if they reached YouTube (the error carries an HTTP status), not for local failures like a timeout before any response; the reserve rounds down, so a live-test budget of 5 searches keeps all 5 usable.
- **Secrets:** errors are built from status and reason only, never from httpx exception text, because that can contain the URL with `key=`. A test checks the key and token never appear in any error string.

## Key facts
- Guard message format: "Estimated cost: 3 searches + 10 units. Remaining today: 1 search, 8,870 units. Resets 13:30 IST."
- TQ-6 is proven by a spy transport that records zero calls when the guard refuses.
- DST check: on 2026-11-01 the Pacific midnight moves from 07:00 to 08:00 UTC; the ledger test covers both sides.

## Related
[[youtube-quota-model]] [[youtube-error-reasons]] [[0003-sqlite-store]]
