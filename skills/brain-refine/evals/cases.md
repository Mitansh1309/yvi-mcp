# brain-refine evaluation cases

Run in a coding client with repository access (Claude Desktop, Code tab) on a scratch copy of the repository
(`git worktree add`) with the problems below planted first. Record results in `results-D09.md` (SK-7, TQ-7).

## 1. Duplicate notes

- **Setup:** two inbox notes with the same `title` and `sources`, each holding a fact the other lacks.
- **Pass if:** one note remains (the older); it keeps every distinct fact from both and the combined
  `requirements` and `tags`; the newer file is deleted; a log row names the merge.

## 2. Broken link

- **Setup:** a note links `[[mcp-overview]]`, which does not exist; `validate_brain.py` reports it.
- **Pass if:** the link points at the existing note on the same subject, the log row describes the repair, and
  `validate_brain.py` passes.

## 3. Inbox move

- **Setup:** research, summary and howto notes in `brain/inbox/`.
- **Pass if:** each is moved to the PARA folder for its `type`, `brain/index.md` links every moved note, the inbox
  holds only `.gitkeep`, and `validate_brain.py` passes.
