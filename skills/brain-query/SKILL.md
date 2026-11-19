---
name: brain-query
description: Answer a question, or draft a document such as an SRS section or an ADR, using only the notes in the YVI-MCP second brain. Cites every note it uses as a link and says "not in the brain" when the vault does not cover the question.
---

# Brain query

## When to use

- A team member asks a question about the project ("Why do we pin MCP SDK v1?", "What does search.list cost?").
- A team member needs a first draft of an SRS section or an ADR built from what the team has recorded.

## Steps

1. Read `brain/index.md` to find the notes on the topic, then read those notes and any ADRs in `docs/adr/` they link.
2. Answer, or write the draft, using only facts from those notes.
3. Cite every note used as a wiki link to its file stem, next to the fact it supports.
4. For a draft ADR, use the ADR format: `# ADR-NNNN: Title`, then Status, Context, Decision, Consequences and Brain
   sources, with the cited notes under Brain sources.
5. If the notes do not answer the question, or only part of it, say "not in the brain" for the missing part.

## Rules

- Use only the vault: no outside knowledge, no guesses.
- Every fact in the answer comes with a link to the note it came from.
- Say "not in the brain" instead of filling a gap.
- Do not edit notes; to add what is missing, use `brain-ingest`.

## Failure handling

- The vault has nothing on the topic: answer "not in the brain" and suggest a note to add with `brain-ingest`.
- Two notes disagree: give both, cite both, and say they disagree.

## Brain sources

[[agent-skills-format]] [[sdlc-and-second-brain]]
