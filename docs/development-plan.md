# Development plan (SE-4)

Extract of Part A of the Master Build Plan v1.0: calendar, Git workflow and the Day Gate. Per-day task blocks
(Part C) are tracked as GitHub issues labelled `day-NN`. Contracts are in [`contracts.md`](contracts.md).

## Team

| Code | Member | Role | Owns |
|---|---|---|---|
| MS | Mitansh Shringi | Tech lead · MCP layer · CI · release | `server/`, `cli.py`, `errors.py`, `config.py`, `runtime.py`, `logging_setup.py`, `.github/`, `scripts/day_gate.py`, `scripts/gen_*`, `tests/e2e/` |
| PK | Parth Kapoor | Platform · API · OAuth · quota · cache · security | `providers/`, `transports/live.py`, `transports/quota.py`, `transports/caching.py`, `auth/`, `quota/`, `cache/`, `services/me.py` |
| SS | Shaurya Singh | Intelligence · similarity · recommendations · analytics | `services/text.py`, `services/similarity.py`, `services/similar_*.py`, `services/recommendations.py`, `services/engagement.py`, `transports/fixture.py`, `scripts/make_corpus.py` |
| SH | Shrivathsan | Curation · playlists · skills · brain · user docs | `parsing/constraints.py`, `parsing/chapters.py`, `services/lookup.py`, `services/playlist_*.py`, `services/plan_store.py`, `skills/`, `brain/` structure |

`parsing/urls.py` and `parsing/durations.py` are written by SS on Day 1. Everyone writes brain notes, reviews PRs and
writes negative tests in their own area. A file is changed only by its owner unless a task block says otherwise.

## Calendar and master schedule

Day 1 is **Thursday 19 Nov 2026**; Day 11 is **Sunday 29 Nov 2026**. The **gatekeeper** runs that evening's Day Gate.

| Day | Date | Phase | Gatekeeper | MS | PK | SS | SH |
|---|---|---|---|---|---|---|---|
| 1 | Thu 19 | P1 Foundations | MS | Repo, CI, skeleton, errors, config | Google Cloud, models, protocols | URL + duration parsing | Brain, AGENTS.md, validators |
| 2 | Fri 20 | P1 Design | PK | Architecture, ADRs, MCP server, schemas | API provider, fake provider | Text engine, synthetic corpus | Constraint parser, chapters, brain skills |
| 3 | Sat 21 | P2 Platform | SS | Wiring, formatting, logging, runner | Live transport, quota ledger, guard | Fixture transport (simulated API) | Lookup service (FR-8) |
| 4 | Sun 22 | P2 Platform | SH | Lookup + quota tools | OAuth, token store, auth CLI | Similar videos (FR-1) | Planner: candidates + selection |
| 5 | Mon 23 | P3 Features | MS | FR-1 tool, auth tool, resources, prompts | Cache, cache/quota CLI | Similar channels (FR-2) | Planner preview, plan store |
| 6 | Tue 24 | P3 Features | PK | Plan + create tools, FR-2 tool, me resources | User data, write scope, read-only | Recommendations (FR-3) | Playlist creator (FR-5 write) |
| 7 | Wed 25 | P3 Features | SS | FR-3/FR-4/analysis tools, tool reference | Live tests, observability | Engagement analysis (FR-4) | Playlist analysis, skill draft |
| 8 | Thu 26 | P4 Skills | SH | local-check skill, 3-OS CI | Security test suite | Performance tests, calibration | video-to-playlist skill + evals |
| 9 | Fri 27 | P4 Hardening | MS | Traceability, coverage 80/90 | Negative tests, reliability | Negative tests, test plan | Brain evals, refine, Stage 3 review |
| 10 | Sat 28 | P5 Docs + interop | PK | Interop on 3 clients, README | Live verification, setup test | Test report, algorithms doc | User guide, skills guide |
| 11 | Sun 29 | P5 Release | MS (all) | v1.0.0 release | Security sign-off | Acceptance checklist | Stage 4 review, demo trace |

**Stage mapping.** Stage 1 (Requirements) closes at the Day 1 gate. Stage 2 (Design) closes at the Day 3 gate.
Stage 3 (Testing and CI) closes at the Day 9 gate. Stage 4 (Review and demo) is Day 11.

## Daily rhythm (IST)

| Time | What happens |
|---|---|
| 10:00 | `git checkout main && git pull && uv sync`. 10-minute call: each person reads their block title and names any blocker. Each person opens their task issue (template `task`), label `day-NN`. |
| 10:15 to 17:30 | Work in your branch. Commit at least every 2 hours and push. Merge any `contract` PR first. |
| by 17:30 | Open your PR with the template filled in, including the **Daily update** paragraph and **Visual**. CI must be green. |
| 17:30 to 18:30 | Review the PR assigned to you. Approve or request changes. Author fixes immediately. |
| by 19:00 | All PRs merged in the order given for the day. |
| 19:00 to 20:00 | **Day Gate** run by the gatekeeper; everyone online to fix problems. |
| 20:00 | Tag `day-NN` pushed, gate issue closed. Nothing else merges to `main` until next morning. |

## Git workflow

- **Repository.** `yvi-mcp` on MS's GitHub account, private. Collaborators: all four, plus the instructor/TA when asked.
- **Branches.** `dNN/<code>-<slug>`, e.g. `d04/ss-similar-videos`. One branch per task block.
- **Commits.** Conventional Commits with requirement IDs: `feat(similarity): score candidates [FR-1.3]`. Types:
  `feat`, `fix`, `test`, `docs`, `chore`, `ci`, `refactor`.
- **Pull requests.** Title `[D04][SS] Similar videos service (FR-1)`. Body uses the PR template, with
  `Closes #<task issue>`.
- **Review.** The named reviewer pulls the branch, runs `uv run pytest -q`, checks the block's "Done when" list, then
  approves. Doc-only PRs can be reviewed on GitHub.
- **Merge.** Use **Create a merge commit**, so every member's individual commits stay in history (SB-6). Then delete
  the branch.
- **Conflicts.** `git pull --rebase origin main`. If `pyproject.toml` or `uv.lock` conflicts, keep both dependency
  lists, run `uv lock`, re-run the tests and force-push your branch only.
- **Shared-file rules.**
  - Only MS edits `server/app.py`, `server/tools.py`, `server/resources.py`, `server/prompts.py` and `cli.py`. Other
    members expose service functions and sub-CLIs that MS registers.
  - Only the gatekeeper edits `CHANGELOG.md` and `docs/daily/`.
  - Contract changes need a PR labelled `contract`, approved by MS, merged before other PRs that day.
- **Branch protection on `main`.** Pull request required, 1 approval, required checks `lint`, `test`, `validators`,
  `secrets`, no force pushes, no direct pushes.

## The Day Gate (end-of-day review on GitHub)

The gate is a GitHub issue created from the `day-gate` template. Nobody starts the next day's work until the gate has
passed or each failure has an assigned fix issue.

1. **Open the gate issue.** The gatekeeper creates `Day NN gate` from the template and pastes that day's checklist.
2. **Run the gate.** Once all PRs are merged, the gatekeeper runs
   `git checkout main && git pull && uv sync --locked && uv run python scripts/day_gate.py --day NN`. It prints a
   PASS/FAIL table. Paste it into the issue as a comment.
3. **Run the demos.** Run each Demo command in the checklist, tick the boxes, and attach screenshots or terminal output.
4. **Approve.** Each member checks the items for their own block and comments `Approved – <code>`.
5. **Publish.** The gatekeeper opens and merges PR `[DNN] Daily report`. It adds `docs/daily/day-NN.md` (the four
   individual paragraphs, the gate table, and the project update) and updates `CHANGELOG.md`. Then they push the tag
   `git tag -a day-NN -m "Day NN gate passed" && git push origin day-NN` and close the issue.
6. **On failure.**
   - Open a `bug` issue (label `day-NN`, with the requirement ID).
   - The owner fixes it by 10:30 next morning in `dNN/<code>-fix-<slug>`, with a regression test (TQ-8) and an entry in
     `docs/defect-log.md`.
   - The fix PR merges before that day's other PRs. The gatekeeper re-ticks the item, then tags.

## When something blocks you

- **Never wait for someone else's code.** Code against `contracts.md` and test with `FakeYouTubeProvider` or fixture mode.
- **If a contract looks wrong,** say so in the sync. MS decides, and the fix goes in a `contract` PR merged first that day.
- **If your block overruns,** push what passes, open a `carry-over` issue for the rest, and tell the gatekeeper.
  Carry-overs merge first the next morning; the gate item stays unticked until then.
- **If the live API misbehaves or quota runs out,** keep working in fixture mode (`YVI_MODE=fixture`).
