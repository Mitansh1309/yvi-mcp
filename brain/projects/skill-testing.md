---
title: Testing the video-to-playlist skill
type: howto
date: 2026-11-29
author: SH
tags: [skills, testing, evals, sk-1]
requirements: [SK-1, SK-6, SK-7, TQ-7]
sources: ["skills/video-to-playlist/evals/cases.md", "tests/e2e/test_skill_flow.py", "scripts/package_skills.py"]
---

## Summary

- A skill is tested at two levels. The tool chain is tested in code; the assistant's behaviour (stopping for a yes,
  asking for a missing duration, explaining an error) can only be checked in a real client.
- `tests/e2e/test_skill_flow.py` runs the five SK-1 tool calls through an in-memory MCP client in fixture mode and
  checks that each output feeds the next: the plan's videos come from what the user could see in steps 2 or a
  search, and the analysis numbers match the plan.
- `skills/video-to-playlist/evals/cases.md` holds five manual cases, each with the input, the expected tool sequence
  and pass criteria. They are run in Claude Desktop with the skill zip installed and recorded in a dated results
  file (SK-7).
- `scripts/package_skills.py` builds `dist/skills/<name>.zip` with the folder at the zip root, which is what the
  Claude apps expect for an uploaded skill.

## Key facts

- Run each eval case in a new conversation, so an earlier plan or token cannot leak into it.
- The private-seed case does not raise a tool error: `get_video_details` returns the video in `errors` with
  `NOT_FOUND`, so the skill must read `errors` and stop.
- The budget case uses `YVI_BUDGET_SEARCH=2`: `find_similar_videos` needs 3 searches, so the quota guard refuses it
  before any search runs and nothing later is called.
- The fixture quota ledger persists across sessions in the data directory, so a budget case also counts searches
  used earlier that day.
- `validate_skills.py` checks the format; it cannot check behaviour, which is why the manual cases exist.

## Related

[[sk1-skill-design]] [[agent-skills-format]] [[client-setup]]
