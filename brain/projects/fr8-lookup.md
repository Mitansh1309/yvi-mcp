---
title: FR-8 lookup service
type: howto
date: 2026-11-21
author: SH
tags: [lookup, fr-8, services]
requirements: [FR-8.1, FR-8.2, FR-8.3, FR-8.4, FR-8.5, CON-7, FR-5.4]
sources: ["src/yvi_mcp/services/lookup.py", "tests/unit/test_lookup.py", "tests/integration/test_lookup_fixtures.py"]
---

## Summary

- `services/lookup.py` turns any video or channel reference into data the tools can show, using only read methods.
- `resolve` parses locally first: video ids and channel ids cost no API call, handles and usernames cost one channels
  call, and `/c/` custom names cost one channel search (`via="custom_search"`).
- `get_video_details` fetches up to 50 videos in one batched call; each bad ref becomes an `ItemError` instead of
  failing the whole request.
- Invalid refs are rejected before any API call (FR-8.3); missing ids become `NOT_FOUND` "Video not found, private
  or deleted".
- Non-public, live and upcoming videos are still returned, each with a warning (FR-8.5).
- `to_video_view` adds the URL, `h:mm:ss` duration, category name, chapters and a truncated description (FR-8.4).
- `search_videos` makes one search (50 results when filters are on), enriches with one `videos` call and filters by
  duration and by the video's own language.

## Key facts

- Not-found channels raise `NOT_FOUND` with the hint "Check the handle or paste the channel URL".
- Chapters are parsed from the full description before it is truncated.
- Search results keep search order: `rank` is the position after filtering, `score=None`, and `reasons` holds the
  original "search rank N".
- With a duration or language filter on, videos with an unknown duration or language are dropped, and a warning
  says how many results the filters removed.
- `published_after` accepts a date, a datetime or an ISO date string.
- In fixture mode `PRIVATE0001` is not returned by `videos.list`, so it shows up as `NOT_FOUND`; `LIVENOW0001` is
  returned with a live warning.
- Hindi videos in the synthetic corpus have Hindi titles, so English queries do not find them.

## Related

[[youtube-api-methods]] [[youtube-quota-model]] [[fr5-constraint-grammar]] [[0009-quota-model]]
