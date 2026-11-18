# ADR-0002: Token storage

## Status

Accepted, 2026-11-19. Resolves TBD-2.

## Context

After `yvi-mcp auth login`, the server holds a Google OAuth refresh token that can read (and, after incremental
consent, write to) the user's YouTube account. IR-15 requires tokens in the operating-system credential store where
available, otherwise in an encrypted file with owner-only permissions, outside the repository. NFR-SEC-1 forbids
tokens in logs, tool results or the repository. The server must run on Windows, macOS and Linux (NFR-QUAL-4), and CI
runners have no credential store at all.

## Decision

- **First choice: `keyring`** (Windows Credential Manager, macOS Keychain, Linux Secret Service), service `yvi-mcp`,
  user `oauth`. Selected by a save/load round-trip test at start-up.
- **Fallback: an encrypted file** in `YVI_DATA_DIR`: the credentials JSON encrypted with Fernet (`cryptography`) in
  `token.enc`, with the key in a separate `token.key`. Both files are created with `0600` permissions on POSIX.
- `auth_status` reports which backend is in use (`keyring`, `file` or `none`), never the token itself.
- `auth logout` revokes the token with Google, deletes it from whichever store holds it, and purges per-user cache.

## Consequences

- On machines with a working keyring the token never touches disk in our data directory.
- The file fallback protects against casual disclosure (backups, copying the data folder) but not against an attacker
  who can read both files as the same user, because the key sits next to the ciphertext. This is accepted for a
  single-user local tool and documented in `docs/security.md`.
- **Windows:** `chmod 0600` has no effect; the files rely on the user profile's default ACLs. Tests skip the
  permission assertion on Windows.
- CI and headless Linux fall back to the file store automatically; `PYTHON_KEYRING_BACKEND=keyring.backends.fail.Keyring`
  forces the fallback in tests.
- `token.*` and `*.sqlite3` are in `.gitignore`, and gitleaks scans every PR, so a token cannot be committed by accident.

## Brain sources

[[oauth-testing-mode]]
