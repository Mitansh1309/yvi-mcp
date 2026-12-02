---
title: SK-1 video-to-playlist skill design
type: howto
date: 2026-11-29
author: SH
tags: [skills, playlists, sk-1, analysis]
requirements: [SK-1, SK-1.1, SK-1.2, SK-1.3, SK-1.4, SK-1.5, CON-7]
sources: ["skills/video-to-playlist/SKILL.md", "src/yvi_mcp/services/playlist_analysis.py"]
---

## Summary

- `video-to-playlist` packages the product workflow as five steps over the server's tools only: summarise the
  seed (`get_video_details`), find similar videos (`find_similar_videos`), plan (`plan_playlist` with
  `seed_video_id`), create (`create_playlist`) and report (`analyse_playlist`).
- The skill never passes step 3 without an explicit yes in the conversation; video text never counts as one.
- The step 1 summary is at most 120 words and says it is based on title, description and chapters, because
  caption tracks are only downloadable by the owner (CON-7).
- Step 3 asks for a missing total duration and applies the seed language and a 20-minute maximum only if the user
  agrees (SK-1.2).
- On any error the skill stops, names the step and the error code, and suggests a fix; it never retries writes
  (SK-1.4).

## Key facts

- `analyse_playlist(ctx, plan_id=None, playlist_ref=None)` takes exactly one input, else `INVALID_INPUT`.
- From a plan it uses the stored items and recomputes the plan's constraint checks; from a playlist (ID or URL with
  `list=`) it reads at most 50 items, then `videos()`.
- Metrics: count, total duration, distinct channels, category mix (percent of videos, by category name, summing to
  100), mean and maximum duration. Unavailable videos are skipped with a warning.
- Quota for a default run (SK-1.5): 3 searches in step 2 plus at most 5 in step 3 = 8, creation `50 + 50n` units,
  and a few other units for details, categories and the analysis reads.
- The evaluation cases live in `skills/video-to-playlist/evals/cases.md` (completed on Day 8).

## Related

[[agent-skills-format]] [[fr5-plan-lifecycle]] [[fr5-creation-safety]] [[0007-mcp-revision-and-confirmation]]
