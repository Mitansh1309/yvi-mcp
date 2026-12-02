# Stage 3 test plan

## Scope

Verify the five core features, authentication, quota and cache handling, the MCP interface, and the five
skills against the SRS. Cover successful workflows, invalid input, unavailable data, and partial failures.
Check that results include the required links, warnings, and explanations and that playlist writes require
user confirmation.

## Test levels and tools

| Level | Coverage | Runner and data |
| --- | --- | --- |
| Unit | Parsers, TF-IDF, scoring, playlist selection, quota estimation and error mapping | pytest with fake providers or stubs and temporary SQLite where needed |
| Integration | Services over the provider, transport, cache and ledger, plus authentication and token storage | pytest with the synthetic YouTube corpus and mocked HTTP |
| System | MCP tools, resources and prompts, the playlist sequence, and stdio startup | MCP in-memory and stdio clients |
| Security | Write-path audit, confirmation, untrusted metadata, token handling, schema fuzzing and secret scanning | pytest, Hypothesis and CI secret and dependency checks |
| Performance | Cached latency, large-profile engagement, local scoring and selection, startup, memory and quota limits | pytest, psutil, fixture transport and the per-call ledger |
| Live smoke | Public YouTube reads and response shape parity | Scheduled or manual live workflow with a fixed budget |
| Skill evaluation | User-visible workflows, confirmation, failure handling and evidence citations | Recorded fixtures or reproducible automated checks |

## Environments

- Use Python 3.12 with dependencies resolved from `uv.lock`. Fixture mode is the default for pull request
  tests. Each test uses synthetic data and an isolated data directory.
- The CI test job runs the offline suite on Ubuntu. The local-check job covers Ubuntu, macOS and Windows
  by installing dependencies, running tests, initializing the stdio server and fetching a fixture video.
  [CI workflow](../.github/workflows/ci.yml)
- The separate live workflow runs on Ubuntu against Google's YouTube Data API. Its key is supplied through
  the repository secret. [Live workflow](../.github/workflows/live.yml)

## Entry and exit criteria

Begin a test run with locked dependencies, a reproducible fixture corpus, and the SRS IDs for the
requirements being verified. Use the following commands for a local Stage 3 check.

```bash
uv sync --locked
uv run python scripts/make_corpus.py --check
uv run python scripts/day_gate.py --day 9
```

Close Stage 3 when the fixture tests and required CI jobs are green, the generated tool reference and
traceability matrix are current, and every SRS requirement has a test or an inspection record. Day 9
requires at least 80% overall coverage and 90% in `services/similarity.py`, `parsing/durations.py`,
`services/playlist_planner.py`, `quota/ledger.py`, and `quota/guard.py`. The intelligence work has a
90% target for each of its owned modules. Record the skill evaluation outcomes and link significant
defects to their fixes and regression tests. [Testing conventions and gate definitions](contracts.md#b11-testing-conventions)

## SRS test coverage

| Requirement | Verification | Location |
| --- | --- | --- |
| TQ-1 | Test functions and modules with controlled inputs and expected outputs | [Unit suite](../tests/unit/) |
| TQ-2 | Exercise the provider, fixture transport, cache, ledger and services together | [Integration suite](../tests/integration/) |
| TQ-3 | Exercise FR-1 to FR-5 and the playlist workflow through MCP | [End-to-end suite](../tests/e2e/) |
| TQ-4 | Verify errors, warnings and empty results for invalid inputs, missing resources and provider or account failures | [Feature negative tests](../tests/integration/test_negative_intelligence.py), [integration suite](../tests/integration/) |
| TQ-5 | Run offline checks on each PR and real API smoke tests separately | [CI workflow](../.github/workflows/ci.yml), [live workflow](../.github/workflows/live.yml) |
| TQ-6 | Verify over-budget calls stop before contacting the provider and successful calls stay within Table 7 limits | [Quota guard tests](../tests/unit/test_guard.py), [quota budget tests](../tests/integration/test_quota_budgets.py) |
| TQ-7 | Evaluate SK-1 through SK-5 and retain inputs, outcomes and evidence | [Skill directories](../skills/), [SK-1 fixture evaluation](../skills/video-to-playlist/evals/results-D08.md) |
| TQ-8 | Pair every significant defect with a regression test and a defect-log entry | `docs/defect-log.md`, [test suites](../tests/) |

The separate security requirement is covered by the fixture security suite and CI checks. [Security controls](security.md)

## Live budget

Run marked live tests through the scheduled workflow or on demand. The workflow allows five searches
and 500 other quota units per run. It serializes live jobs so overlapping runs avoid competing for the
same budget. Keep ordinary PR checks in fixture mode. Record the live run link and observed usage when
reporting its results. [Live workflow](../.github/workflows/live.yml)

## Regression and skill evaluation

For each significant defect, add a test that fails on the affected behavior and passes with the fix.
Mark it with the relevant SRS ID. Record the report date, requirement, observed failure, fix PR and
test reference in the defect log.

Before a stage submission, evaluate each applicable skill and record the input, expected tool sequence or
output, observed result, client and mode, and evidence. Record the pass or fail decision per case and link
any failure to its defect. Preserve the result files with the corresponding skill.
