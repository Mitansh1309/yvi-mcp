# Changelog

All notable changes to this project are documented in this file.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added (Day 5)

- Response cache in SQLite with per-type lifetimes capped at 30 days; repeated reads cost no quota (FR-7.7, FR-7.8).
- `yvi-mcp cache clear [--user-only]` and `yvi-mcp quota status`; `auth logout` purges cached personal data (IR-5).
- `find_similar_videos` and `auth_status` tools (FR-1, FR-6.4).
- Resources `youtube://video/{video_id}`, `youtube://channel/{channel_id}`, `yvi://quota/status` and prompts
  `build_playlist`, `explain_similarity` (IR-7).
- Similar channels service and ADR-0004 similarity weights (FR-2).
- Playlist plan preview with constraint checks, infeasibility reasons and single-use confirmation tokens (FR-5.5–5.7).

### Fixed (Day 5)

- Similar-channels test reused cached data between runs after the cache landed (#26).
