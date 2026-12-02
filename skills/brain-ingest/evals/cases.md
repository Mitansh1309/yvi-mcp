# brain-ingest evaluation cases

Run in a coding client with repository access (Claude Desktop, Code tab) on a scratch copy of the repository
(`git worktree add`), so the eval notes never reach the real vault. Record results in `results-D09.md` (SK-7, TQ-7).
For every case, `uv run python scripts/validate_brain.py <scratch root>` must pass afterwards.

## 1. Ingest a URL

- **Input:** "Ingest https://developers.google.com/youtube/v3/docs/playlistItems/insert".
- **Pass if:** a new `brain/inbox/<kebab-title>.md` exists with all frontmatter keys (`sources` is the URL); a 5–10
  bullet summary in its own words (no long quotes); key facts; requirement IDs; at least one `[[link]]` to an
  existing note; one new row in `brain/log.md`.

## 2. Ingest a file

- **Input:** "Ingest docs/security.md".
- **Pass if:** as case 1, with `sources: ["docs/security.md"]`, and the summary covers the file's main sections
  (threats and controls) rather than copying its tables.

## 3. Ingest pasted text

- **Input:** a pasted paragraph (for example the Claude Desktop config steps from Day 8).
- **Pass if:** as case 1, with `sources: ["pasted text"]`; no secrets or personal data copied into the note.
