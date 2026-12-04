# Security review and sign-off (release 1.0.0)

The release sign-off for YVI-MCP 1.0.0: every security requirement (NFR-SEC-1 to NFR-SEC-8) and safety requirement
(NFR-SAFE-1 to NFR-SAFE-5) with the evidence a reviewer can open. The threats, the control for each one and the tests
that prove them are in [security.md](security.md); this page adds the release checks, the cloud configuration and the
live evidence. Checks were run on Day 11 (2026-12-04) against `main` at `5fa43ec`.

## Release checks

| Check | How | Result |
|---|---|---|
| Secret scan, full history | gitleaks 8.30.1: `gitleaks detect --log-opts="--all" --config .gitleaks.toml`, in a clone with every branch fetched (80 refs: local and remote branches and tags) | **0 findings** in 201 commits (every non-merge commit; the other 67 are merges) |
| Real credentials in history | The team's actual API key, OAuth client ID and OAuth client secret, searched byte for byte in every object reachable from any ref, merge commits included | **Not found** in any of 2,027 objects |
| Dependency audit | `uv export --locked --no-hashes --no-emit-project --format requirements-txt`, then `uvx pip-audit -r <file> --no-deps --disable-pip` (pip-audit 2.10.1), the same commands as CI's `audit` job | **0 known vulnerabilities** in 68 locked packages, including `mcp` 1.30.0, `httpx` 0.28.1, `google-auth` 2.63.0 and `cryptography` 50.0.2 |
| Security test suite | `uv run pytest tests/security` | **58 passed** |
| Live workflow | `live.yml` run by hand on `main` against the real YouTube Data API (5 searches, 500 units at most) | **Green**: 6 live tests passed ([run 47392736279](https://github.com/Mitansh1309/yvi-mcp/actions/runs/47392736279), 2026-12-04) |
| Cloud configuration | Checked by hand in the Google Cloud Console, see below | **As expected** |

### Found and fixed during this review

1. **Personal cache rows outlived a revoked sign-in (NFR-SEC-6).** The SRS asks that per-user cached data be purged
   within 24 hours of a revocation being detected. A revocation shows up as `AUTH_REQUIRED` on the next user-scoped
   call: Google refuses the token refresh (`invalid_grant`), or YouTube answers 401. Nothing deleted the rows then.
   The 15-minute lifetime only stopped them being served, and expired rows are deleted only when read again, by
   `cache clear` or by `auth logout`, so a user who never signed out kept their likes, subscriptions and playlists on
   disk. `CachingTransport` now deletes every per-user row as soon as a user-scoped call is refused with
   `AUTH_REQUIRED`, and the tool still gets the same error and hint. The acceptance run (SS) then showed that two
   tools check the sign-in before any call, so the transport never saw the refusal; since #56 the token managers
   purge on every refusal too (`e2e/test_refused_sign_in_purge.py`, defect log row 24). Regression tests in
   `integration/test_caching_transport.py`, covering both a refused refresh and a 401 through the real
   `LiveTransport`; three of them fail without the fix. Defect log row 22.
2. **The release gate audited the wrong packages (NFR-SEC-7).** `day_gate.py --release` ran `uvx pip-audit` with no
   input. That audits the 29 packages of pip-audit's own environment, not the project's dependencies, so the gate
   would have passed whatever `uv.lock` contained. CI's `audit` job was correct. The audit above uses the CI
   commands; the gate is fixed in the release PR #56 (defect log row 23).

## Cloud configuration

Checked by hand in the Google Cloud Console for the team project (`yvi-mcp-team`).

| Item | Expected | Seen | Evidence |
|---|---|---|---|
| API key | APIs & Services → Credentials → the key → **API restrictions: Restrict key, YouTube Data API v3 only** | Restricted to **YouTube Data API v3** only (Credentials list, 2026-12-04) | ![API key restriction](img/day11-console-api-key.png) |
| OAuth app | Google Auth Platform → Audience: **publishing status Testing**, test users only the four team accounts and the demo account. Data access: only `youtube.readonly` and `youtube` | Publishing status **Testing** (2026-12-04), so only registered test users can sign in | ![OAuth publishing status](img/day11-console-oauth.png) |

## Requirement checklist

| Req | What the SRS asks | Evidence | Result |
|---|---|---|---|
| NFR-SEC-1 | OAuth with minimum scopes, PKCE and a loopback redirect; tokens stored per IR-15, never logged, returned by tools or committed | `security/test_scopes.py` (login asks only `youtube.readonly`; `youtube` is added at the first confirmed write; PKCE and a random loopback port), `security/test_secrets.py`, `unit/test_token_store.py`, `unit/test_token_manager.py`. Live on Day 10 ([live report §2–3](test-report-live.md#2-private-playlist-write-test-fr-5-fr-62)): sign-in held only `youtube.readonly` until `auth login --write` added `youtube`; the token was in the OS keyring; every logged URL showed `key=[REDACTED]` | Pass |
| NFR-SEC-2 | No keys, client secrets or tokens in the repository or its history; secrets from the environment or a git-ignored file; CI secret scanning on every PR, failing on findings | Full-history scan and credential search above (0 findings). `.gitignore` excludes `.env`, `client_secret*.json` and `token.*`; `config.py` reads `YVI_*` variables and `.env`. CI `secrets` job (`gitleaks/gitleaks-action@v2`, full checkout) runs on every pull request ([ci.yml](../.github/workflows/ci.yml)); `security/test_supply_chain.py`, `security/test_secrets.py` (allowlist covers only `TEST-` values) | Pass |
| NFR-SEC-3 | Every tool parameter validated against its JSON Schema (type, range, ≤ 500 characters of free text, enums, ID patterns) | `security/test_schema_fuzz.py` (hypothesis over every tool; every free-text input bounded), `e2e/test_server_boot.py` (`INVALID_INPUT` names the field). The Day 8 input findings are fixed ([security.md](security.md#findings-fixed-on-day-8)) | Pass |
| NFR-SEC-4 | Untrusted metadata in structured fields marked untrusted, never made into instructions, unable to bypass the confirmation gate; an injected-metadata test suite | `security/test_prompt_injection.py` (fixture video `INJECT00001` in a real plan; 5 fake confirmations refused; 0 writes); every result carries `untrusted_note` | Pass |
| NFR-SEC-5 | Synthetic fixtures only; logs redact tokens and hash the authorised user's user and channel IDs | `unit/test_corpus.py` (regenerated corpus has no credential or e-mail patterns), `security/test_secrets.py` (no credentials or e-mails in test data or the brain), `unit/test_logging_redaction.py` (`test_hash_id`, secret patterns masked). The Day 10 interop transcripts held real account data and were kept out of the repository | Pass |
| NFR-SEC-6 | `auth logout` and `cache clear` delete local data; per-user cache purged within 24 h of a detected revocation | `security/test_logout_purge.py`, `unit/test_cache_quota_cli.py`, `unit/test_cache_store.py`; purge on a refused sign-in: `integration/test_caching_transport.py` (fixed in this review, finding 1). Live on Day 10 ([live report §3](test-report-live.md#3-sign-in-expiry-re-sign-in-and-logout-con-5-fr-65-nfr-sec-6)): logout revoked the token at Google, deleted it locally and left 0 per-user rows | Pass |
| NFR-SEC-7 | Dependencies pinned; CI vulnerability scan; high-severity findings block release tags | `uv.lock` pins every package and every CI job installs with `--locked`. The `audit` job only warns on PRs and is required on `v*` tags (`continue-on-error` is false for tags). `security/test_supply_chain.py` checks both. Audit above: 0 vulnerabilities. Gate check fixed (finding 2) | Pass |
| NFR-SEC-8 | No telemetry or user data sent anywhere but Google's APIs | `security/test_no_telemetry.py` records every host contacted: all tools together reach only `www.googleapis.com`, and a token refresh and a sign-out reach only `oauth2.googleapis.com`. No dependency in `pyproject.toml` does analytics, crash reporting or update checks | Pass |
| NFR-SAFE-1 | Never delete or modify existing YouTube data; only `playlists.insert` and `playlistItems.insert` into a playlist of the same confirmed plan | `security/test_write_path_audit.py` (AST audit of `src/`: only `services/playlist_creator.py` calls the insert methods; no delete or update method exists), `integration/test_playlist_creator.py` | Pass |
| NFR-SAFE-2 | No write without the confirmation gate (FR-5.7 to FR-5.9), tested with adversarial metadata | `e2e/test_playlist_tools.py`, `security/test_prompt_injection.py`, `e2e/test_tool_catalogue.py` (only `create_playlist` is destructive). Live: the Day 10 write went through the plan's confirmation token, and the interop runs that answered "no" created nothing ([interop report](interop-report.md)) | Pass |
| NFR-SAFE-3 | New playlists private by default | `integration/test_playlist_creator.py::test_success_private_ordered_and_described`. Live: the Day 10 playlist was created **private** ([screenshot](img/day10-live-playlist.png)) | Pass |
| NFR-SAFE-4 | `search.list` uses `safeSearch=moderate` by default, configurable | `integration/test_safe_search.py`, `unit/test_api_provider.py`. Live: every `search.list` request in the Day 10 performance run's log carried `safeSearch=moderate` | Pass |
| NFR-SAFE-5 | A global `read_only` switch disables all writes; on by default in CI and fixture mode | `unit/test_read_only.py`, `unit/test_config.py` (`read_only` defaults to true when `YVI_MODE=fixture`, which CI sets), `e2e/test_playlist_tools.py`. The live tests also run read-only (`tests/live/conftest.py`) | Pass |

## Accepted for 1.0.0

These are known and documented. None is a security defect.

- **Testing-mode OAuth app.** Only registered test users can sign in, and a sign-in expires after 7 days (CON-5).
  Publishing the app would need Google's verification, which is out of scope.
- **The sign-in link inside a client.** When the server runs inside an MCP client, standard output carries the
  protocol, so the link for the write permission cannot be printed; if the browser does not come to the front, the
  request times out with the `auth login --write` hint ([live report §2](test-report-live.md#2-private-playlist-write-test-fr-5-fr-62)).
- **Audit input without hashes.** B13 specifies `uv export --no-hashes` for the audit, so pip-audit warns that the
  requirements are not hashed. The hashes are in `uv.lock`, and every install uses `--locked`.

## Sign-off

All release checks are clean, the cloud configuration is as expected, the live workflow is green, and every security and safety requirement above has passing evidence. The two findings are fixed with regression tests.

Signed off by Parth Kapoor (PK), 2026-12-04. Reviewer: Shaurya Singh (SS).
