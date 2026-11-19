---
title: YouTube API error reasons and how we map them
type: research
date: 2026-11-19
author: PK
tags: [youtube, errors, api]
requirements: [IR-12, IR-4, IR-18, FR-6.3, CON-6]
sources: ["https://developers.google.com/youtube/v3/docs/errors", "https://developers.google.com/youtube/v3/docs/core_errors"]
---
## Summary
- YouTube errors come back as `{"error": {"code": 403, "message": "...", "errors": [{"reason": "quotaExceeded", "domain": "youtube.quota"}]}}`. The **reason** string is the useful part; the HTTP status alone is ambiguous (403 means quota, rate limit, missing channel or missing scope).
- OAuth token errors use a different, flat shape: `{"error": "invalid_grant", "error_description": "..."}`. Our mapper reads both.
- `providers/errors.py: map_api_error(status, body)` checks the reason first, then falls back on the status (401, 429, 404, 400, 5xx). Anything unknown becomes `UPSTREAM_ERROR`.
- The original reason is kept in `YviError.api_reason` for logs (IR-12); users see our message plus a "Next step" hint (IR-4).
- Error messages never include the request URL, so the API key cannot leak through an error string.
- Only `backendError`, 5xx and rate limits are worth retrying; `quotaExceeded` must never be retried (IR-18) because every retry also costs quota.

## Key facts
| Reason | Our code |
|---|---|
| `quotaExceeded`, `dailyLimitExceeded` | `QUOTA_EXCEEDED` |
| `rateLimitExceeded`, `userRateLimitExceeded`, HTTP 429 | `RATE_LIMITED` |
| `youtubeSignupRequired` | `CHANNEL_REQUIRED` (account has no channel, CON-6) |
| `insufficientPermissions`, `forbidden` | `INSUFFICIENT_SCOPE` |
| HTTP 401, `authError`, `invalid_grant` | `AUTH_REQUIRED` (7-day Testing-mode expiry, FR-6.3) |
| `videoNotFound`, `playlistNotFound`, `channelNotFound`, `subscriptionNotFound` | `NOT_FOUND` |
| `invalidParameter`, `badRequest`, other 400 | `INVALID_INPUT` |
| `backendError`, 5xx, timeouts | `UPSTREAM_ERROR` |

- `videos.list` with ids does **not** error for missing or private ids; it just leaves them out. The provider therefore skips missing ids, and the lookup service reports them per item (FR-8.5).

## Related
[[youtube-quota-model]] [[oauth-testing-mode]] [[0009-quota-model]]
