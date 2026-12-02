---
name: brain-refine
description: Tidy the YVI-MCP second brain. Moves inbox notes into the PARA folders by their type, merges duplicate notes (same title or same sources), repairs broken links, updates brain/index.md and logs every change in brain/log.md, always through a pull request.
---

# Brain refine

## When to use

- `brain/inbox/` has notes waiting to be filed.
- Two notes cover the same thing, or `scripts/validate_brain.py` reports broken links.
- Before a stage review, to leave the vault clean.

## Steps

1. Create a branch `dNN/<code>-brain-refine` from an up-to-date `main`.
2. For each note in `brain/inbox/`, move it by its `type`:
   - `research`, `summary`, `howto` → `brain/resources/`
   - `decision`, `ai-session`, `moc` → `brain/projects/`
   - `review` → `brain/projects/`, or `brain/archive/` once its stage is closed
3. Find duplicates: notes with the same `title` or the same `sources`. Merge them into the older note, keep every
   distinct fact, combine `tags`, `requirements` and `sources`, then delete the newer file.
4. Repair links: point every link to a merged or renamed note at the note that remains. Links resolve by file stem,
   so moving a file does not break them.
5. Update `brain/index.md` so it links every note, in the right section.
6. Append one row per change to `brain/log.md`: date, `brain-refine`, author, the notes touched, what changed.
   Write the names of deleted or renamed notes in backticks, not as `[[links]]`: the validator checks links in the
   log too, so a link to a note that no longer exists breaks it.
7. Run `uv run python scripts/validate_brain.py` and fix every problem it reports.
8. Commit, push and open a pull request. Never push straight to `main`.

## Rules

- Never delete information: a merge keeps every distinct fact from both notes.
- Never change who wrote a note: keep the original `author` and `date`.
- Every change goes through a pull request (SB-5).
- No secrets in any note.

## Failure handling

- Two notes look alike but disagree on a fact: do not merge them; list both in the pull request description.
- `validate_brain.py` still fails after one fix attempt: stop and show its output.

## Brain sources

[[para-method]] [[agent-skills-format]]
