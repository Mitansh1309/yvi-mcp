---
title: OAuth flow and scopes in YVI-MCP
type: howto
date: 2026-11-21
author: PK
tags: [oauth, auth, google, security]
requirements: [FR-6.1, FR-6.2, FR-6.3, FR-6.4, FR-6.5, IR-13, IR-14, IR-15, CON-5]
sources: ["https://developers.google.com/identity/protocols/oauth2/native-app"]
---
## Summary
- `uv run yvi-mcp auth login` runs Google's **installed-app flow**: a PKCE code verifier is generated, the browser opens Google's consent page, and Google redirects to a temporary `http://localhost:<random port>` listener with a code that is exchanged for tokens (IR-13). We never see the password.
- **Scopes:** `youtube.readonly` at login (FR-6.1). `youtube` (manage account) is requested only when a confirmed `create_playlist` first needs it, via `TokenManager.ensure_write_scope()` with `include_granted_scopes=true`, so the read scope is kept (FR-6.2, IR-14). `auth login --write` asks for both up front.
- **Storage:** the token goes to the OS keyring if a save/load round-trip works, else to Fernet-encrypted `token.enc` + `token.key` in the data dir (ADR-0002). The client secret is not copied into the store; it is read from `YVI_CLIENT_SECRETS` when a refresh is needed.
- **Refresh:** `access_token(level)` refreshes expired access tokens automatically. `invalid_grant` (revoked, or the 7-day Testing-mode expiry, CON-5) becomes `AUTH_REQUIRED: Sign-in expired (Testing-mode tokens last 7 days). Next step: Run: uv run yvi-mcp auth login` (FR-6.3). Public reads keep working with the API key.
- **Status:** `auth status` / the `auth_status` tool show signed in, scopes, channel yes/no, expiry, storage, never token values (FR-6.4).
- **Logout:** revokes at `oauth2.googleapis.com/revoke` (token in the POST body, not the URL), deletes the stored token, purges per-user cache (FR-6.5; cache purge wired on Day 5).
- **Fixture mode:** `FixtureTokenManager` + `AuthCheckingTransport` simulate `YVI_FIXTURE_AUTH` = ok / none / expired / readonly, so every auth error path is tested offline.

## Key facts
- **Incremental write scope (Day 6):** `ensure_write_scope(timeout_s=120)` returns at once if `youtube` is already granted. Otherwise it runs the consent in a worker thread (`yvi-consent`) with `include_granted_scopes`, waits at most `timeout_s`, and merges the newly granted scopes with the stored ones (Google may return only the new scope). No answer in time, a denial, or a consent without `youtube` all give `INSUFFICIENT_SCOPE` with the hint `Run: uv run yvi-mcp auth login --write`, and nothing is saved. A user who is not signed in at all gets `AUTH_REQUIRED` and no consent window.
- In fixture mode `YVI_FIXTURE_AUTH=readonly` makes `ensure_write_scope` raise `INSUFFICIENT_SCOPE`, which is how the creator's scope path is tested offline.
- `run_local_server` prints the login URL to stdout by default; inside the MCP server that would corrupt the protocol (IR-19), so the URL is printed only by the CLI.
- After login the CLI makes one `channels.list mine=true` call (1 unit, in the ledger) to record whether the account has a channel (CON-6).

## Related
[[oauth-testing-mode]] [[0002-token-storage]] [[youtube-error-reasons]]
