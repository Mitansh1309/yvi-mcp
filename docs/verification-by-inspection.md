# Verification by inspection and demonstration

Requirements that an automated test cannot verify on its own: constraints, assumptions, dependencies, process
rules and live or client-side behaviour. Each row gives the method, the evidence a reviewer can open, and the
status. `scripts/gen_traceability.py` reads the Req and Status columns: every ID listed here counts as covered in
[traceability.md](traceability.md), which shows the status of each record and lists every **Partial** and
**Pending** row as outstanding evidence. A status must start with Verified, Partial or Pending, or `--check`
fails. Rows marked **Pending** have their evidence scheduled for a later day; they are updated when it lands.

Methods: **Inspection** (reading code, configuration, documents or history), **Demonstration** (running the
product, a client or a workflow and recording the result). Facts below were checked on Day 9 (2026-11-30)
against `main` at `e286173`, and rechecked after #44, #43 and #45 merged (`f5fc847`): test and PR counts and the
brain skill, Stage 3 and defect-log evidence.

| Req | Method | Evidence | Status | By |
|---|---|---|---|---|
| CON-1 | Inspection | All YouTube access goes through `providers/api_provider.py` and `transports/live.py`, whose base URL is `https://www.googleapis.com/youtube/v3`. No scraping or third-party data library is a dependency (`pyproject.toml`). `security/test_no_telemetry.py` records every host contacted while all tools run: only `www.googleapis.com` and `oauth2.googleapis.com`. | Verified | MS |
| CON-2 | Inspection | One Google Cloud project, recorded with its Console quota page in [ADR-0009](adr/0009-quota-model.md) and `docs/img/day01-quota-console.png`; the quota model and budgets assume that single project's allocation. | Verified | MS |
| CON-10 | Inspection | 39 pull requests merged; on `main`'s first-parent history every commit except the initial one is a "Merge pull request" commit. CI (`.github/workflows/ci.yml`) runs on every PR. 12 ADRs in `docs/adr/`. The rules for assisted development are in `AGENTS.md`. Review coverage: see NFR-BR-3. | Verified | MS |
| AS-1 | Demonstration | The Day 6 live check read the test account's liked videos (`videos.list?myRating=like`), which needs a Google sign-in by a registered test user while the consent screen is in Testing mode ([ADR-0006](adr/0006-liked-video-timestamp.md), "Live check"). Testing-mode limits are in `brain/resources/oauth-testing-mode.md`. | Verified | PK |
| AS-2 | Demonstration | Claude Desktop called the tools, showed each call and used the structured results in the five SK-1 evaluation runs (`skills/video-to-playlist/evals/results-D08.md`, screenshots in PR #40). Elicitation is optional: `create_playlist` also accepts the confirmation token (FR-5.9). The full client matrix is NFR-QUAL-5. | Verified | SH |
| AS-3 | Inspection | Costs and buckets are read from `src/yvi_mcp/data/quota.toml` (CON-3), not hard-coded; tested by `unit/test_ledger.py` and `integration/test_quota_budgets.py`. | Verified | PK |
| AS-4 | Inspection | The fixture corpus includes a video with no tags (`NOTAGS00001`) and one with an injected description (`INJECT00001`); every result carries `untrusted_note`, and `security/test_prompt_injection.py` proves injected text cannot trigger a write. | Verified | PK |
| AS-5 | Inspection | The liked-time proxy and its live check are recorded in [ADR-0006](adr/0006-liked-video-timestamp.md). | Verified | PK |
| AS-6 | Inspection | `quota/ledger.py` computes the quota day and reset in Pacific Time; `unit/test_ledger.py` and `unit/test_guard.py` check the reset shown as 13:30 IST. Background in `brain/resources/youtube-quota-model.md`. | Verified | PK |
| DEP-1 | Demonstration | The live workflow (`live.yml`) passed against the real YouTube Data API on 2026-11-29 (manual run) and 2026-11-30 (scheduled run); Google OAuth was used live in the Day 6 check (AS-1). When the API is unavailable, tools return `UPSTREAM_ERROR` after retries (`integration/test_negative_platform.py`). | Verified | PK |
| DEP-2 | Inspection | MCP Python SDK `mcp` 1.30.0, pinned below 2 in `pyproject.toml` and locked in `uv.lock`; the chosen SDK and protocol revision are in [ADR-0001](adr/0001-language-and-sdk.md) and [ADR-0007](adr/0007-mcp-revision-and-confirmation.md). | Verified | MS |
| SK-1.1 | Demonstration | Evaluation case 1 passes only if the summary is at most 120 words and says it is based on the title, description and chapters (`skills/video-to-playlist/evals/cases.md`); result: Pass (`results-D08.md`). | Verified | SH |
| SK-1.2 | Demonstration | Evaluation case 5 (no duration given): the skill asked "How long should the playlist be?" before calling `plan_playlist`. Case 1: it asked before defaulting the language. Results in `results-D08.md`. | Verified | SH |
| SK-1.4 | Demonstration | Evaluation case 4 (private seed) stops at step 1 and names `NOT_FOUND` (passed after the fix in defect-log #12); case 3 stops at step 2 with `QUOTA_BUDGET_INSUFFICIENT`. `SKILL.md` forbids retrying a write. | Verified | SH |
| SK-3 | Demonstration | brain-ingest evaluation, 3 cases (a URL, a file, pasted text): 3/3 pass (`skills/brain-ingest/evals/cases.md`, `results-D09.md`, #45). | Verified | SH |
| SK-4 | Demonstration | brain-refine evaluation, 3 cases (a duplicate, a broken link, an inbox move): 3/3 pass, case 2 after a fix to the skill (defect-log row 20) (`skills/brain-refine/evals/`, #45). The whole-vault refine PR (SB-5, `d09/sh-brain-refine`) has not been opened yet. | Partial: whole-vault refine PR pending (SH, Day 9) | SH |
| SK-5 | Demonstration | brain-query evaluation, 3 cases (a known fact with citations, an unknown fact, an ADR skeleton): 3/3 pass (`skills/brain-query/evals/`, #45). | Verified | SH |
| SK-7 | Inspection | video-to-playlist: 5 cases, 5/5 pass in Claude Desktop (`results-D08.md`), including a declined confirmation (case 2) and a quota-insufficient case (case 3). brain-ingest, brain-refine and brain-query: 3 cases each, 9/9 pass (`results-D09.md`, #45). local-check (SK-2) has no evaluation set; it is checked by its unit tests and the three-OS CI job. | Partial: local-check has no evaluation set (MS) | SH |
| NFR-PERF-2 | Demonstration | Live p95 on a cold cache for the four heavy tools, 3 runs each (`live_smoke.py --oauth --perf`), recorded in `docs/test-report-live.md`. | Pending (PK, Day 10) | PK |
| NFR-QUAL-1 | Inspection | Layered design (MCP interface → services → provider) in `docs/architecture.md`; YouTube is reached only through the `YouTubeProvider` protocol (`providers/base.py`) and writes only from `services/playlist_creator.py` (`security/test_write_path_audit.py`). The `lint` CI job runs `ruff check` and `ruff format --check` on every PR. | Verified | MS |
| NFR-QUAL-4 | Demonstration | The `local-check` CI job runs the server unmodified on ubuntu-latest, macos-latest and windows-latest; all three passed on PR #42 and on `main` after it. | Verified | MS |
| NFR-QUAL-5 | Demonstration | Client × scenario matrix for Claude Desktop, MCP Inspector and Claude Code in `docs/interop-report.md`, closing TBD-8 in [ADR-0008](adr/0008-interop-clients.md). | Pending (MS, Day 10) | MS |
| NFR-QUAL-6 | Demonstration | Errors: every `YviError` carries a next step (`unit/test_error_hints.py`, IR-4). Setup time: a member who did not write the README sets up from it, timed, in `docs/test-report-live.md`. | Pending: setup-time test (PK and SS, Day 10) | PK |
| NFR-BR-1 | Inspection | Attribution and links: every summary says the data is from YouTube and links each item to youtube.com (IR-6, `unit/test_formatting.py`). Storage limits: cache lifetimes and purge (CON-9, FR-7.7, `unit/test_cache_store.py`, `security/test_logout_purge.py`). | Verified | PK |
| NFR-BR-2 | Inspection | `live.yml` runs only on schedule or manual dispatch, with `YVI_BUDGET_SEARCH=5` and `YVI_BUDGET_UNITS=500`; PR CI never calls the live API (B13). | Verified | PK |
| NFR-BR-3 | Inspection | Every change reached `main` through a pull request (see CON-10). 35 of the 42 merged PRs have an approving review on GitHub. #2, #3, #5, #8, #11 and #13 (Days 1–3) were merged without a recorded approval, and #39 was merged after its review's requested changes were made, without a new approval. | Partial: 7 PRs without a recorded approval | MS |
| NFR-BR-4 | Inspection | Secrets live only in `.env` (git-ignored) and the `YVI_API_KEY` repository secret. `AGENTS.md` rule 5 forbids printing, logging or committing them. gitleaks scans every PR, and `security/test_secrets.py` scans `tests/`, data and `brain/` (where session notes are kept) for keys, tokens and e-mail addresses: none found. | Verified | PK |
| TQ-1 | Inspection | `tests/unit/`: 683 tests on `main` after the Day 9 PRs, run by the `test` CI job on every PR. Levels and tools in `docs/test-plan.md`. | Verified | MS |
| TQ-2 | Inspection | `tests/integration/`: 281 tests (services over the real transport chain with the fixture API, cache, ledger, token store). | Verified | MS |
| TQ-3 | Inspection | `tests/e2e/`: 105 tests through an MCP client session, covering every tool, resource and prompt (`e2e/test_tool_catalogue.py`). | Verified | MS |
| TQ-SEC | Inspection | `tests/security/`: 58 tests (scopes, token storage, secret scan, schema fuzzing, prompt injection, PII scan, purge, telemetry), mapped to each NFR-SEC ID in `docs/security.md`. | Verified | PK |
| TQ-7 | Inspection | Evaluation sets and results: video-to-playlist `results-D08.md` (5/5); brain-ingest, brain-refine, brain-query `results-D09.md` (3/3 each, #45). Missing: an evaluation set for local-check (SK-2). Results are summarised in the test report on Day 10. | Partial: local-check has no evaluation set (MS) | SH |
| TQ-8 | Inspection | `docs/defect-log.md` lists every defect since Day 1 with its fix PR and regression test (#44). | Verified | PK |
| SB-1 | Inspection | `validate_brain.py` (CI) requires every `[[wikilink]]` to resolve; notes list requirement IDs in `requirements:`, shown per ID in [traceability.md](traceability.md). | Verified | SH |
| SB-2 | Inspection | Stage review notes in `brain/reviews/`: the Stage 3 review is `stage-3-review.md` (#45). No review notes were written at the end of Stages 1 and 2. | Partial: Stage 1 and 2 notes missing | SH |
| SB-3 | Inspection | `validate_skills.py` and `validate_adrs.py` (CI) require a resolving brain link in every SKILL.md and ADR; tested in `unit/test_validators.py`. | Verified | SH |
| SB-4 | Inspection | `AGENTS.md` is at the repository root. | Verified | MS |
| SB-5 | Inspection | Brain changes reach `main` only through pull requests (first-parent history, see CON-10); the whole-vault refine is its own PR (SH, Day 9). | Verified | SH |
| SB-6 | Inspection | Notes by author (frontmatter): MS 10, PK 11, SH 13, SS 9. Commits touching `brain/` on `main`: Mitansh Shringi 9, Parth Kapoor 10, Shaurya Singh 9, Shrivathsan 10. | Verified | SH |
| SE-1 | Inspection | The SRS is `docs/srs/SRS_YVI-MCP_v1.0.docx`; its IDs are `docs/srs/requirements.txt`. | Verified | MS |
| SE-2 | Inspection | `docs/architecture.md` (flowcharts, class diagram, sequence diagrams in Mermaid) and `docs/design.md`; algorithm detail in `docs/algorithms.md` (SS, Day 10). | Verified | MS |
| SE-3 | Inspection | 12 ADRs in `docs/adr/`, each citing a brain note, enforced by `validate_adrs.py` in CI. | Verified | MS |
| SE-4 | Inspection | `docs/development-plan.md`: team ownership per module, the calendar, the Git workflow and the Day Gate. | Verified | MS |
| SE-5 | Inspection | [traceability.md](traceability.md), generated by `scripts/gen_traceability.py` and checked in CI (`--check`); tested by `unit/test_gen_traceability.py`. | Verified | MS |
| SE-6 | Inspection | `providers/base.py` defines the `YouTubeProvider`, `Transport` and `Clock` protocols; `providers/fake.py` and `transports/fixture.py` implement them for tests. | Verified | MS |
| SE-7 | Inspection | Developer API documentation: `docs/tool-reference.md`, generated and checked in CI. User documentation: README and `docs/user-guide.md` (Day 10). | Partial: user guide pending (SH, Day 10) | MS |
