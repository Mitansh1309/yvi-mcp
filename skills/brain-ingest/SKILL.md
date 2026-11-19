---
name: brain-ingest
description: Capture a URL, a file path or pasted text as a new note in the YVI-MCP second brain. Creates brain/inbox/<kebab-title>.md with full frontmatter, a 5-10 bullet summary in your own words, key facts, related requirement IDs and links to related notes, then appends a row to brain/log.md.
---

# Brain ingest

## When to use

- A team member gives a URL, a file path or pasted text to add to the second brain.

## Steps

1. Read the input (URL, file path or pasted text).
2. Create `brain/inbox/<kebab-title>.md` from `brain/templates/note.md` with full frontmatter: `title`, `type`, `date`,
   `author`, `tags`, `requirements`, `sources`.
3. Write a 5-10 bullet summary in your own words under `## Summary`.
4. Write the key facts under `## Key facts`.
5. Put the related requirement IDs in `requirements`, and wiki links to related notes under `## Related`.
6. Append a row to `brain/log.md`: date, skill, author, notes, summary.

## Rules

- No copying long passages.
- No secrets.

## Failure handling

- If the input cannot be read, stop and say which input failed and why.

## Brain sources

[[agent-skills-format]]
