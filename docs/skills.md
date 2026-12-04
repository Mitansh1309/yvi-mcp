# Skills

YVI-MCP ships five Agent Skills in `skills/`. A skill is a folder with a `SKILL.md` file that teaches an assistant a
repeatable workflow. One skill is for users of the server; the other four are for the team building it.

| Skill | For | What it does |
|---|---|---|
| `video-to-playlist` | Users | Turns one YouTube video into a confirmed playlist of similar videos: summarises the video from its metadata, finds similar videos, plans to your constraints, waits for your yes, creates the playlist and reports its statistics (SK-1). |
| `local-check` | Team | Checks that the project works on this computer: build, tests, start the server over stdio, fetch one video, clean shutdown, then a PASS/FAIL table (SK-2). |
| `brain-ingest` | Team | Adds a URL, a file or pasted text to the second brain as a new note in `brain/inbox/` (SK-3). |
| `brain-refine` | Team | Tidies the vault: files inbox notes, merges duplicates, repairs links, updates `brain/index.md`, through a pull request (SK-4). |
| `brain-query` | Team | Answers a question or drafts an SRS section or ADR from the vault only, citing every note it uses (SK-5). |

`video-to-playlist` needs the yvi-mcp server connected to the same client (see the README, "Connect a client").
The team skills need a client that can read and edit the repository, such as Claude Code.

## Build the skill zips

Claude apps install a skill from a zip file whose root is the skill folder. Build one zip per skill:

```bash
uv run python scripts/package_skills.py                    # all skills → dist/skills/<name>.zip
uv run python scripts/package_skills.py video-to-playlist  # just one
```

`dist/` is git-ignored. Rebuild the zip after any change to a skill, then upload it again.

## Install in Claude Desktop or claude.ai

1. Build the zips (above).
2. Open **Settings → Capabilities** and make sure **Create and edit files** (code execution) is on; skills need it.
3. Open **Settings → Plugins**, choose the **Skills** filter, then **Browse plugins** and upload a skill from a
   file. In some versions the upload button is under **Settings → Capabilities → Skills** instead.
4. Choose `dist/skills/video-to-playlist.zip`. The skill appears under **Active**; make sure it is switched on.
5. Start a new chat and try: "Make me a 1 hour playlist like LA000000001, max 15 minutes per video." The reply
   starts with "Ran skill" when the skill is used.

To update a skill, remove the old one (**⋯ → Remove**) and upload the new zip.

## Install in Claude Code

Claude Code reads skills from folders, so no zip is needed. Copy the skill folder into one of:

- `.claude/skills/<name>/` in the repository, for this project only;
- `~/.claude/skills/<name>/` (Windows: `%USERPROFILE%\.claude\skills\<name>\`), for every project.

```bash
mkdir -p .claude/skills
cp -r skills/brain-query .claude/skills/        # Windows PowerShell: Copy-Item -Recurse skills\brain-query .claude\skills\
```

Start a new session; the skill is picked up from its description, or run it by name (for example `/brain-query`).

## Use each skill

- **video-to-playlist:** give a YouTube video and a length, for example "a 1 hour playlist like this one, max 15
  minutes per video". It shows a preview and stops; nothing is created until you say yes.
- **local-check:** "Run local-check", or `uv run python skills/local-check/scripts/local_check.py --mode fixture`
  directly. Read the PASS/FAIL table; the skill lists the fix for each failing step.
- **brain-ingest:** "Ingest https://…", "Ingest docs/security.md", or paste text and say "ingest this".
- **brain-refine:** "Run brain-refine". It works on its own branch and ends with a pull request.
- **brain-query:** ask a question ("What does search.list cost?") or "Draft an ADR for …". Anything the vault does
  not cover is answered "not in the brain".

## Check and test skills

- `uv run python scripts/validate_skills.py` checks every `SKILL.md`: the name, the description length and a
  `## Brain sources` section with at least one link to a vault note (SK-6).
- Each skill has evaluation cases and recorded results in `skills/<name>/evals/` (SK-7).
