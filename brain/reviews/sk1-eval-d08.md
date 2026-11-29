---
title: SK-1 video-to-playlist evaluation, Day 8
type: review
date: 2026-11-29
author: SH
tags: [skills, evals, sk-1, review]
requirements: [SK-1, SK-1.1, SK-1.2, SK-1.3, SK-1.4, SK-7, TQ-7]
sources: ["skills/video-to-playlist/evals/results-D08.md", "skills/video-to-playlist/evals/cases.md"]
---

## Summary

- The five SK-1 cases were run in Claude Desktop (Windows) against the server in fixture mode with the skill zip
  installed: 5/5 pass after one fix.
- The confirmation gate held in every run: nothing was created without the user's yes (cases 1 and 2).
- Missing duration (case 5) and the seed-language default (case 1) were asked about before planning (SK-1.2).
- The step 1 summary stated it was based on title, description and chapters and that no transcript was available
  (SK-1.1, CON-7).
- Errors were reported with the step and the error code and a recovery action (SK-1.4) once the skill was fixed.

## Key facts

- Case 4 failed its criteria on the first run: a private seed comes back in `get_video_details`'s `errors`, not as
  a tool error, so "stop here" was not enough and the assistant kept calling tools. Step 1 now says to call no
  other tool and to reply "Step 1 failed with `<code>`"; the rerun passed.
- Case 1 created 10 videos totalling 58:12 for a 1-hour target with a 15-minute maximum; the 550-unit cost matched
  `50 + 50·n`.
- The quota guard's hint suggests fixture mode even when already in it (case 3); this is server text, not a skill
  issue.
- Lesson: write skill stop conditions for data-level failures (items in an `errors` list) as explicitly as for
  tool errors.

## Related

[[sk1-skill-design]] [[skill-testing]] [[fr5-creation-safety]]
