# Day 05 – Cache, similar channels, playlist preview

Mon 23 Nov 2026 (gate run Thu 26 Nov 2026) · Phase 3 Features · Gatekeeper MS

## Individual updates

**MS – FR-1 in clients** ([#25](https://github.com/Mitansh1309/yvi-mcp/pull/25)). Similar videos and auth status are
now tools, and clients can browse video, channel and quota resources and use two guided prompts
(`build_playlist`, `explain_similarity`). Resource errors carry the same `CODE: message Next step: hint` text as tools.

**PK – Caching** ([#24](https://github.com/Mitansh1309/yvi-mcp/pull/24),
fix [#26](https://github.com/Mitansh1309/yvi-mcp/pull/26)). Read responses are now cached with per-type lifetimes
(24 h metadata, 6 h search, 15 min personal data, never more than 30 days). A repeated request costs zero quota and is
recorded as a cache hit. Users can clear the cache from the CLI (`yvi-mcp cache clear [--user-only]`), `yvi-mcp quota
status` prints the quota table, and logout wipes personal data.

**SS – FR-2 works** ([#22](https://github.com/Mitansh1309/yvi-mcp/pull/22)). Similar channels are found from a URL,
handle or ID, using profiles built from each channel's recent uploads. Subscriber count plays no part in the ranking,
and every result is explained. ADR-0004 records the scoring weights.

**SH – Full plan preview** ([#21](https://github.com/Mitansh1309/yvi-mcp/pull/21)). "2 hours of linear algebra, no
video over 20 minutes, in English" now returns a complete preview: ordered videos, total time, a pass/fail check per
constraint, the exact creation cost, and a single-use confirmation token valid for 15 minutes. Impossible requests
explain which constraint is the problem. Non-ASCII confirmation tokens are rejected cleanly (review fix).

## Gate result

`uv run python scripts/day_gate.py --day 5` on `main` + #26 (`048e6b3`):

| check               | result | seconds |
|---------------------|--------|---------|
| uv lock --check     | PASS   |     0.0 |
| ruff check          | PASS   |     0.1 |
| ruff format --check | PASS   |     0.1 |
| pytest              | PASS   |    31.7 |
| validate_brain.py   | PASS   |     0.2 |
| validate_skills.py  | PASS   |     0.2 |
| validate_adrs.py    | PASS   |     0.2 |
| make_corpus.py      | PASS   |     0.2 |

PASS: 0 failed, 0 skipped.

Demos (fixture mode, in-memory MCP client):

- **Cache:** `get_video_details LA000000001` twice. The first call costs 2 units (the video plus the one-time
  category list); the second costs 0 units with 1 cache hit. The checklist expected 1 unit; the extra unit is the
  category lookup, which is loaded once per process.
- **FR-1:** `find_similar_videos LA000000001` returns a ranked table with a "Why" column (e.g. "shares terms: rank,
  span, linear; same category: Education; shared topic categories"). Shown through the MCP client rather than a
  Claude Desktop screenshot.
- **FR-2 and planner:** `uv run pytest tests/integration/test_planner.py tests/integration/test_similar_channels.py -q`
  → 30 passed (happy path, infeasible paths, 3-search FR-2 budget).
- **CLI:** `uv run yvi-mcp quota status` prints the bucket table; `uv run yvi-mcp cache clear` prints
  "Removed 7 cached responses."
- **Resources and prompts listed:** `yvi://quota/status`, `youtube://video/{video_id}`,
  `youtube://channel/{channel_id}`; prompts `build_playlist`, `explain_similarity`.

**Defect found at the gate:** after #24 and #22 merged, `main` CI failed in
`test_subscriber_counts_do_not_affect_ranking_and_hidden_counts_are_omitted`: its second run was served the first
run's cached channel data. The cache behaved as designed (FR-7.8); the test now uses a separate data directory (#26).

## Project update

Two of the five core features are done as services and FR-1 is live in clients. Similar videos is usable from any MCP
client with explanations. Similar channels is complete as a service. Repeated reads are free thanks to the cache. The
playlist feature can now produce a complete, checked preview and a confirmation token. Next: writing to YouTube
(behind explicit confirmation), personal recommendations, and the playlist tools.
