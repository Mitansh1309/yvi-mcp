---
title: "AI session: Day 4 OAuth, token store and auth CLI"
type: ai-session
date: 2026-11-21
author: PK
tags: [ai-session, oauth, keyring, testing]
requirements: [FR-6.1, FR-6.3, IR-13, IR-15, IR-19]
sources: []
---
## Summary
- **Goal:** build sign-in (PKCE loopback flow), token storage with fallback, refresh and scope checks, the `auth` CLI and fixture-mode auth checks, with an AI coding assistant (Claude Code).
- **What worked:** checking the installed library signatures first (`InstalledAppFlow.run_local_server`, `Credentials.from_authorized_user_info`) and injecting the consent function, keyring module and HTTP client, so no test opens a browser, touches the real Windows Credential Manager or calls Google.
- **Found during the session:** `run_local_server` prints "Please visit this URL…" to stdout by default. Inside the MCP server (incremental write consent on Day 6) that would break the stdio protocol, so `run_consent(show_url=False)` passes an empty prompt; only the CLI shows the URL.
- **Design choices:** the keyring probe runs lazily (only when auth is used), so building a context in tests never writes to the OS credential store; the client secret stays in `YVI_CLIENT_SECRETS` instead of being duplicated into the token store; revoke sends the token in the POST body so it never appears in a URL.
- **Integration:** `build_context` now builds the token manager and passes it to `LiveTransport` (bearer tokens) or wraps the fixture transport in `AuthCheckingTransport`. A refused personal-data call costs 0 units because it never reaches YouTube.
- **Review:** every line read before commit; ruff's password check flagged fake `TEST-` values, marked explicitly instead of disabling the rule.

## Key facts
- Live step that only a person can do: `uv run yvi-mcp auth login` in a browser with a test-user account.

## Related
[[oauth-flow]] [[oauth-testing-mode]] [[0002-token-storage]]
