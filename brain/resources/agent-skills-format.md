---
title: Agent Skills format (SKILL.md)
type: research
date: 2026-11-19
author: SH
tags: [skills, agents, format]
requirements: [SK-3, SK-6]
sources: ["https://agentskills.io/specification", "https://docs.claude.com/en/docs/agents-and-tools/agent-skills/overview"]
---

## Summary

- A skill is a folder whose entry point is `SKILL.md`: YAML frontmatter, then Markdown instructions.
- The frontmatter must have `name` and `description`; the description says what the skill does and when to use it.
- Assistants load skills progressively: only name and description at start-up, the body when the skill is triggered, and
  extra files (scripts, references) only when the body points to them.
- Because the description is all the assistant sees up front, it must name the trigger situations clearly.
- Optional sub-folders such as `scripts/` and `evals/` keep the main file short.
- A skill folder can be zipped and installed in an MCP client such as Claude Desktop, one of the project's target clients.
- Our project adds one house rule: every skill cites the notes it was built from in `## Brain sources`.

## Key facts

- `name`: lowercase letters, digits and hyphens, at most 64 characters, must not contain "claude" or "anthropic".
- `description`: 1 to 1024 characters.
- The folder name must equal `name`.
- Our body sections (B12): When to use, Steps, Rules, Failure handling, Brain sources.
- `scripts/validate_skills.py` checks all of the above on every PR (SK-6).
- Project skills: `video-to-playlist`, `local-check`, `brain-ingest`, `brain-refine`, `brain-query`.

## Related

[[para-method]] [[sdlc-and-second-brain]] [[yvi-mcp]]
