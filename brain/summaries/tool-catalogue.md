---
title: Tool catalogue (13 tools, 6 resources, 2 prompts)
type: summary
date: 2026-11-29
author: MS
tags: [mcp, tools, docs]
requirements: [IR-1, IR-6, IR-8, SE-7, FR-3, FR-4, SK-1.3]
sources: ["docs/tool-reference.md", "docs/contracts.md"]
---

## Summary

- The full parameter-by-parameter reference is generated: `docs/tool-reference.md`, written by
  `scripts/gen_tool_reference.py` from the running server (fixture mode, in-memory client). Never edit it by hand.
- CI's validators job and `day_gate.py --day 7` run `gen_tool_reference.py --check`, so a changed tool signature,
  description or annotation fails CI until the reference is regenerated.
- The generator keeps two hand-written tables, the B4 error codes and the B7 quota formulas per tool. A tool missing
  from either one stops the generator, so a new tool cannot ship without them.
- Tool freeze from Day 7: no new tools after today, only fixes.
- `tests/e2e/test_tool_catalogue.py` checks exactly the 13 B8 tools, that only `create_playlist` is destructive,
  that every tool has an output schema, that the 6 resources/templates and 2 prompts exist, and that every tool that
  returns videos or channels links to youtube.com (IR-6).

## Key facts

| Group | Tools |
|---|---|
| Lookup (FR-8) | `resolve_input`, `get_video_details`, `get_channel_details`, `search_videos` |
| Similarity (FR-1, FR-2) | `find_similar_videos`, `find_similar_channels` |
| Personal (FR-3, FR-4, signed in) | `recommend_videos`, `analyse_engagement` |
| Playlists (FR-5, SK-1.3) | `plan_playlist`, `create_playlist` (the only destructive tool), `analyse_playlist` |
| Status (FR-6, FR-7, no quota) | `get_quota_status`, `auth_status` |

- Day 7 summaries: `recommend_videos` shows the ranked table plus "Profile built from: …", or a cold-start message
  that points to `search_videos`. `analyse_engagement` shows top channel and category tables, the duration histogram
  as text bars in a code block (renders in every client), comparison bullets, and a note on which timestamp each
  trend uses (liked videos are dated by publish date, because YouTube does not say when you liked them).
  `analyse_playlist` shows a metrics table, the category mix and, for a plan, the constraint checks.
- `create_playlist` replays of a finished plan cost 0 units and skip the quota check (PR #32 review).

## Related

[[tool-descriptions]] [[confirmation-ux]] [[fr4-engagement]] [[runner-lifecycle]]
