# Changelog

All notable changes to this project are documented in this file.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [1.0.0] - 2026-12-05

First release. YVI-MCP is an MCP server that lets an AI assistant look up YouTube videos and channels, find similar
ones, recommend videos from the user's own activity, analyse engagement, and plan and create playlists, with quota
control, caching and a confirmation step before anything is written.

### Added

- **13 tools** ([tool reference](docs/tool-reference.md)): `resolve_input`, `get_video_details`,
  `get_channel_details`, `search_videos`, `find_similar_videos`, `find_similar_channels`, `recommend_videos`,
  `analyse_engagement`, `plan_playlist`, `create_playlist`, `analyse_playlist`, `auth_status` and
  `get_quota_status` (FR-1 to FR-8).
- **6 resources**: `youtube://video/{video_id}`, `youtube://channel/{channel_id}`, `youtube://me/liked`,
  `youtube://me/subscriptions`, `youtube://me/playlists` and `yvi://quota/status`. **2 prompts**: `build_playlist` and
  `explain_similarity` (IR-7).
- Playlists are created only after confirmation. The user sees a plan preview with a check for each constraint, then
  confirms with a single-use token bound to the plan, or in the client itself (elicitation). New playlists are
  private (FR-5).
- Google sign-in with PKCE: `youtube.readonly` at login, and `youtube` only when the first confirmed playlist needs
  it. `yvi-mcp auth login | status | logout` (FR-6).
- Quota ledger with budgets per bucket and a reserve; SQLite response cache with lifetimes per call type;
  `yvi-mcp quota status` and `yvi-mcp cache clear` (FR-7).
- Fixture mode: a deterministic synthetic corpus and simulated sign-in states, so development and CI need no YouTube
  account.
- **5 Agent Skills** with recorded evaluations, attached to the release as zips: `video-to-playlist`, `local-check`,
  `brain-ingest`, `brain-refine` and `brain-query`.
- Documentation: README, user guide, skills guide, tool reference, architecture, design, algorithms, 12 ADRs, test
  plan, fixture and live test reports, interoperability report, security review, traceability matrix and acceptance
  checklist.

### Security

- Writes are limited to `playlists.insert` and `playlistItems.insert`, in one module, after confirmation. A read-only
  switch is on by default in fixture mode and CI (NFR-SAFE-1 to NFR-SAFE-5).
- Tokens are kept in the OS keyring (an encrypted file is the fallback) and are never logged or returned. Every log
  record is redacted when it is created. No telemetry (NFR-SEC-1, NFR-SEC-5, NFR-SEC-8).
- Every input is validated against its JSON Schema. YouTube text is marked untrusted and can never confirm a write
  (NFR-SEC-3, NFR-SEC-4).
- `auth logout` revokes the token at Google and purges personal data. Cached personal data is also purged as soon as
  a sign-in is refused (NFR-SEC-6).
- gitleaks runs on every PR. pip-audit runs on every PR and blocks release tags. At release, the full-history secret
  scan and the dependency audit were both clean ([security review](docs/security-review.md); NFR-SEC-2, NFR-SEC-7).

### Fixed

- The release gate (`day_gate.py --release`) ran pip-audit on pip-audit's own environment instead of the locked
  dependencies. It now audits `uv.lock`, exactly like CI.

### Known limitations

- stdio transport only.
- Built on the MCP Python SDK v1 (`mcp` 1.30, pinned below 2), protocol revision 2025-11-25.
- Plans and their confirmation tokens are kept in memory, per server process, for 15 minutes. A restart loses them,
  and so does a client that starts a new server for each request (headless Claude Code, the Inspector CLI).
- The Google OAuth app is in Testing mode: only registered test users can sign in, and a sign-in lasts 7 days.
- With a cold cache on the live API, `find_similar_channels` and `recommend_videos` take 13–15 s, over the 10 s
  target, because their YouTube reads run one after another (#52). Cached calls answer within 1 s.
- Inside a client the server cannot print the Google sign-in link for the write permission. If the browser does not
  open, run `uv run yvi-mcp auth login --write`.
- The Claude Desktop build tested (18.35363.0) shows no MCP resources or prompts. Use them from Claude Code or the MCP
  Inspector.

[Unreleased]: https://github.com/Mitansh1309/yvi-mcp/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/Mitansh1309/yvi-mcp/releases/tag/v1.0.0
