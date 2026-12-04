---
title: Security review and test suite (Day 8)
type: review
date: 2026-11-29
author: PK
tags: [security, testing, oauth, privacy]
requirements: [NFR-SEC-1, NFR-SEC-2, NFR-SEC-3, NFR-SEC-4, NFR-SEC-5, NFR-SEC-6, NFR-SEC-7, NFR-SEC-8, NFR-SAFE-1, NFR-SAFE-2, FR-5.14, IR-14]
sources: ["docs/security.md", "https://owasp.org/www-project-top-10-for-large-language-model-applications/", "https://developers.google.com/identity/protocols/oauth2/native-app"]
---

## Summary

- `tests/security/` proves the main guarantees offline in about 20 s: one module writes to YouTube, injected
  video text cannot trigger a write, secrets never appear in output or logs, odd input never crashes the server,
  logout erases personal data, and nothing is sent anywhere but Google.
- The threat list, the control for each threat and the test that proves it are in `docs/security.md`. That file
  is the place to look first. This note records how the suite is built and what the review found.
- **Live mode without the network.** `security_support.live_over_fixture` runs the server in live mode: the real
  `LiveTransport` adds `key=` and the Bearer token to real `httpx` requests, and an `httpx.MockTransport` answers
  from the fixture corpus. Secrets and telemetry checks therefore cover the requests live mode really makes.
- **Finding 1: the API key reached Claude Desktop's log files.** httpx logs each request URL at INFO. The MCP SDK
  configures the root logger to print to stderr, which clients save to disk. Our redaction only covered our own
  logger. First fix: filters on the `httpx`, `httpcore` and `urllib3` loggers. **Review (Shaurya) showed that is
  not enough:** a logger's filters do not run for records from its child loggers (`httpcore.http11`,
  `urllib3.connectionpool`). Final fix: `install_record_redaction()` replaces the log record factory, so every
  record from any logger is redacted when it is created, before any handler (including ones added later) sees
  it. Why the first test missed the leak: under pytest the root logger already has handlers, so the SDK's
  `basicConfig` does nothing. The test now adds its own root handler, and logs through child loggers too.
- **Finding 2: unchecked input.** Two inputs allowed more than 500 characters (NFR-SEC-3), now capped, with a
  schema test over every free-text parameter. Review also caught that `exclude_channel_ids` accepted malformed
  IDs, which silently excluded nothing; items must now match `CHANNEL_ID_RE`.
- Fuzzing lesson: random arguments almost all stop at `INVALID_INPUT`, which tests validation but not the
  services. The fuzzer starts from a valid call per tool and changes 0–2 fields, so about a quarter of the cases
  succeed and are checked against the output schema.

## Key facts

| Check | How |
|---|---|
| Write path | `ast` over `src/`: calls of `insert_playlist`/`insert_playlist_item` (method, function or `getattr`) only in the creator; the `"playlists.insert"` API names only in the provider and the simulator |
| Injection | INJECT00001 is selected by a 10-minute plan on "instructions"; no summary contains the payload; 5 fake confirmations refused; 0 insert rows in the ledger |
| Secrets | Fake key `TEST-AIzaFAKE…` plus the fixture token; results, log file, stdout, stderr and root logs checked; repository scan ignores values with `TEST` next to them |
| Scopes | The real `run_consent` with `InstalledAppFlow` replaced: `[readonly]` at login, `[readonly, youtube]` incrementally, PKCE and loopback options checked |
| Purge | The real `yvi-mcp auth logout` against an encrypted token file: personal cache rows 0, public rows kept, both token files deleted, refresh token revoked |
| Telemetry | Hosts seen by `httpx.Client.send` and `requests.Session.send`: only `www.googleapis.com` and `oauth2.googleapis.com` |

## Release sign-off (Day 11)

- The sign-off with evidence for all 13 security and safety requirements is `docs/security-review.md`.
- Full-history gitleaks scan: 0 findings. The team's real API key and OAuth client values appear in no git object.
  pip-audit on the locked dependencies: 0 vulnerabilities.
- Two findings. First, per-user cache rows stayed on disk after Google revoked a sign-in. They now go on the first
  `AUTH_REQUIRED` from a user-scoped call (see [[cache-policy]]). Second, the release gate's `uvx pip-audit` had no
  input, so it audited pip-audit's own environment instead of `uv.lock`. Always give pip-audit the exported lock,
  as CI's `audit` job does.

## Related

[[oauth-testing-mode]] [[live-test-policy]] [[fr5-creation-safety]] [[confirmation-ux]] [[cache-policy]] [[0002-token-storage]]
