---
title: Project statement summary (YVI-MCP)
type: summary
date: 2026-11-19
author: SH
tags: [project, scope, srs]
requirements: [FR-1, FR-2, FR-3, FR-4, FR-5, FR-6, FR-7, FR-8, SK-1]
sources: ["docs/srs/SRS_YVI-MCP_v1.0.docx", "YVI-MCP Master Build Plan v1.0 (18 Nov 2026)"]
---

## Summary

- YVI-MCP (YouTube Video Intelligence) is an MCP server in Python 3.12 that lets an AI assistant work with YouTube
  through well-defined tools.
- It finds similar videos (FR-1) and similar channels (FR-2) from one seed, using deterministic text similarity.
- It recommends videos from the signed-in user's likes, subscriptions and playlists (FR-3) and analyses engagement over
  time (FR-4).
- It plans a playlist from a plain-language request with duration, language and count limits, previews it, and only
  creates it on YouTube after the user confirms (FR-5).
- Sign-in uses Google OAuth for desktop apps (FR-6); every call is counted against the YouTube quota and cached (FR-7).
- Any video or channel URL, handle or id is accepted and normalised before any API call (FR-8).
- A `video-to-playlist` skill drives the whole flow end to end (SK-1).
- Everything can run offline in fixture mode against a synthetic corpus, so development spends no quota.

## Key facts

- Team: MS (MCP layer, CI, release), PK (platform, API, OAuth, quota, cache, security), SS (similarity,
  recommendations, analytics), SH (curation, playlists, skills, brain, user docs).
- 11 days: Thu 19 Nov to Sun 29 Nov 2026, with a Day Gate every evening.
- The only YouTube write path is `services/playlist_creator.py`.
- The SRS (IEEE 830, v1.0, 9 Nov 2026) is the source of truth; the build plan fixes contracts in Part B.

## Related

[[sdlc-and-second-brain]] [[agent-skills-format]] [[yvi-mcp]]
