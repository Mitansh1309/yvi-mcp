---
title: OAuth consent screen in Testing mode
type: research
date: 2026-11-19
author: PK
tags: [oauth, google, auth]
requirements: [FR-6, CON-5, IR-13, IR-14, AS-1]
sources: ["https://developers.google.com/identity/protocols/oauth2/native-app", "https://support.google.com/cloud/answer/10311615"]
---
## Summary
- Our Google Cloud project's OAuth consent screen stays in **Testing** publishing status, so the app never needs Google's verification review.
- Only accounts listed as **test users** can sign in (AS-1): the four of us plus one demo account that has a YouTube channel. Anyone else gets "Access blocked: app has not completed verification".
- In Testing mode, **refresh tokens expire after 7 days** (CON-5). Users then have to run `yvi-mcp auth login` again; the server must answer `AUTH_REQUIRED` with that instruction instead of crashing (FR-6.3).
- We use a **Desktop app** OAuth client with the installed-app flow: PKCE plus a loopback redirect to `localhost` on a random port (IR-13). The app never sees the user's password.
- **Scopes:** `youtube.readonly` at login (FR-6.1); the full `youtube` scope only when the user first confirms a playlist creation, requested incrementally (FR-6.2, IR-14).
- The `client_secret_*.json` for a desktop app is not truly secret by Google's own definition, but we still keep it out of the repo and out of AI tools (NFR-SEC-2, NFR-BR-4).

## Key facts
- Wrong client type causes `redirect_uri_mismatch`; it must be "Desktop app".
- Tokens are stored in the OS keyring, with an encrypted-file fallback (ADR-0002).
- A Google account without a YouTube channel can read but cannot create playlists (`youtubeSignupRequired` → `CHANNEL_REQUIRED`, CON-6).

## Related
[[0002-token-storage]] [[youtube-quota-model]]
