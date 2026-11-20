---
title: FR-5 constraint grammar
type: howto
date: 2026-11-19
author: SH
tags: [playlists, parsing, fr-5]
requirements: [FR-5.1, FR-5.2]
sources: ["src/yvi_mcp/parsing/constraints.py", "tests/unit/test_constraints.py"]
---

## Summary

- `parse_playlist_request(text)` reads a plain-language playlist request into topic, total duration, per-video
  maximum and minimum, language and video count.
- Patterns run in a fixed order (per-video limits, then count, then language, then total), and each match is removed
  from the text so it cannot be read twice.
- The first remaining duration is the total; any other duration goes to `unparsed`, as does an unknown language code.
- What is left after removing matches and fillers is the topic, with connector words trimmed from both ends only.
- `merge_constraints(parsed, structured)` lets structured tool arguments win, then parsed values, then defaults, and
  records the source of every field.
- A missing topic or total duration raises `INVALID_INPUT` naming the field (FR-5.2).

## Key facts

- Totals: "2 hours", "2 hrs", "1.5h", "90 min", "1h30", "1 hour 30 minutes", "two hours" (one to twelve), "half an
  hour", "an hour".
- Maximum per video: "no video over/longer than N", "each under N", "max N per video", "videos shorter than N".
- Minimum per video: "at least N each", "no shorts" (1 minute).
- Language: "in Hindi", "Hindi videos", "Hindi language", "language: ta"; names map to ISO 639-1 in
  `parsing/languages.py` (17 languages plus aliases such as Bangla and Mandarin).
- Count: "10 videos", "at most 8 videos".
- Fillers removed: "build/make/create me a playlist", "playlist", "please".
- Defaults: `max_videos=50`, `tolerance_percent=10`, `allow_unknown_language=False`.

## Related

[[project-statement-summary]] [[yvi-mcp]]
