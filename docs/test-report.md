# Day 10 test report

On 2026-12-04 the Day 10 gate passed on `1c79df7`, the merged Day 9 baseline, using
Python 3.12.7 on macOS arm64. The offline suite passed all 1,133 selected tests. All five
critical modules met the coverage gate. Live channel similarity and recommendations missed
the 10 s p95 target. Live engagement and private playlist creation passed. The repeat
performance check and client matrix are pending.
[Test plan](test-plan.md) · [Traceability](traceability.md)

## Offline test results

The gate ran locked dependency, lint, format, pytest, coverage, documentation validator and
generated-file checks. The counts below come from the gate's JUnit XML. The selection
`-m 'not live'` includes the offline shape check under `tests/live/`.
[Day gate script](../scripts/day_gate.py)

| Folder | Passed | Failed or errored | Skipped | Scope |
| --- | ---: | ---: | ---: | --- |
| [Unit](../tests/unit/) | 683 | 0 | 0 | Parsers, scoring, quota, storage and error handling |
| [Integration](../tests/integration/) | 281 | 0 | 0 | Services, fixture transport, cache, quota and negative paths |
| [End-to-end](../tests/e2e/) | 105 | 0 | 0 | MCP tools, prompts, resources and playlist flow |
| [Security](../tests/security/) | 58 | 0 | 0 | Write boundaries, token handling, input and metadata |
| [Performance](../tests/perf/) | 5 | 0 | 0 | Local fixture latency, startup and RSS |
| [Live folder](../tests/live/test_shape_parity.py) | 1 | 0 | 0 | Fixture response shape |
| **Total** | **1,133** | **0** | **0** | **71.0 s pytest wall time** |

Reproduce the gate and collect a JUnit export alongside `coverage.json`.

```bash
YVI_MODE=fixture PYTEST_ADDOPTS=--junitxml=/tmp/yvi-d10-junit.xml uv run python scripts/day_gate.py --day 10
```

Negative tests cover invalid or unavailable inputs, signed-out sessions, exhausted quota,
unsatisfiable plans, and retries. The quota budget suite checks the usage charged to each
tool, including the ten-item playlist flow. The guard tests verify that an over-budget
operation can be refused before contacting the provider.
[Intelligence](../tests/integration/test_negative_intelligence.py) ·
[Platform](../tests/integration/test_negative_platform.py) ·
[Curation](../tests/integration/test_negative_curation.py) ·
[Quota budgets](../tests/integration/test_quota_budgets.py) · [Guard](../tests/unit/test_guard.py)

## Coverage

The gate uses coverage.py's combined statement and branch percentage. The overall figure
includes 4,204 of 4,247 statements and 986 of 1,022 branches. [Coverage gate](../scripts/check_coverage.py)

| Target | Statement coverage | Branch coverage | Combined | Minimum | Result |
| --- | ---: | ---: | ---: | ---: | --- |
| Overall | 98.99% | 96.48% | 98.50% | 80% | Pass |
| `services/similarity.py` | 100% | 100% | 100% | 90% | Pass |
| `parsing/durations.py` | 100% | 100% | 100% | 90% | Pass |
| `services/playlist_planner.py` | 100% | 100% | 100% | 90% | Pass |
| `quota/ledger.py` | 100% | 100% | 100% | 90% | Pass |
| `quota/guard.py` | 100% | 100% | 100% | 90% | Pass |

## Performance

Fixture measurements came from one repeat of the five local tests on the same machine,
using a temporary copy that printed the values from the existing assertions. Timing slack
was 1. The cached p95 is the nearest-rank percentile of 20 warm reads after priming.
The process test sampled resident memory after 20 reads.
[Performance tests](../tests/perf/test_perf_local.py)

| Requirement | Fixture measurement | Limit | Result |
| --- | --- | --- | --- |
| NFR-PERF-1 | Cached `get_video_details` p95, 16 ms | ≤ 1 s | Pass |
| NFR-PERF-3 | Cold engagement over 1,000 video observations, 86 ms | ≤ 15 s | Pass |
| NFR-PERF-4 | Similarity scoring for 200 candidates, 5 ms | < 500 ms | Pass |
| NFR-PERF-4 | Playlist selection from 200 candidates, 41 ms | < 500 ms | Pass |
| NFR-PERF-5 | Stdio initialization, 808 ms | ≤ 3 s | Pass |
| NFR-PERF-5 | Stdio process RSS, 77.4 MB | < 300 MB | Pass |

### Live performance

Parth ran cold-cache tests on 2026-12-04 against the YouTube Data API, using channel
`@3blue1brown`, video `dQw4w9WgXcQ`, and the request “1 hour of linear algebra,
no video over 10 minutes, in English”. NFR-PERF-2 requires a p95 of at most 10 s per tool.
Run 3 included the empty-channel fix. [Full live report from PR #51](https://github.com/Mitansh1309/yvi-mcp/blob/7ddfcec5db917e286c77a2ed5a90dc8e21c1775c/docs/test-report-live.md#1-live-performance-nfr-perf-2-nfr-perf-3)

| Tool | Run 1 | Run 2 | Run 3 | Nearest-rank p95 | Result |
| --- | ---: | ---: | ---: | ---: | --- |
| `find_similar_videos` | 3.0 s | 3.0 s | 3.0 s | 3.0 s | Pass |
| `find_similar_channels` | 14.9 s | 13.6 s | 13.3 s | 14.9 s | Fail |
| `recommend_videos` | 14.3 s | 13.0 s | 13.1 s | 14.3 s | Fail |
| `plan_playlist` | 2.9 s | — | — | 2.9 s (one sample) | Below target in one run |

The quota guard refused the two later planner calls before any request, leaving one
timed run. Fully cold `analyse_engagement` passed NFR-PERF-3 in 10.3 s against the 15 s limit.

Channel similarity and recommendations spend most of their time in roughly 30–40 sequential
YouTube requests at 0.2–0.6 s each. In the first channel run, 13 zero-video channels triggered
uncached upload-list 404s. PR #51 fixes those calls (defect 21). Channel similarity still took
13.3 s after that fix. Parallel reads and re-measurement are tracked in issue #52.
[PR #51](https://github.com/Mitansh1309/yvi-mcp/pull/51) ·
[Issue #52](https://github.com/Mitansh1309/yvi-mcp/issues/52)

## Security

All 58 local security tests passed. They cover restricted YouTube writes, scope and
confirmation enforcement, prompt injection in provider metadata, credential redaction and
logout purge, schema bounds, outbound traffic and dependency checks. The PR workflow also
includes a secret scan. [Security controls and requirement mapping](security.md) ·
[CI workflow](../.github/workflows/ci.yml)

## Skill evaluation results

| Skill | Result | Recorded coverage |
| --- | --- | --- |
| SK-1 video-to-playlist | 5/5 after fix | Standard flow, declined consent, low quota, private seed and missing duration. [Day 8 results](../skills/video-to-playlist/evals/results-D08.md) |
| SK-2 local-check | Automated checks passed. Standalone evaluation pending. | Unit probes and three-OS local-check job on PR #42. [Unit tests](../tests/unit/test_local_check.py) · [PR #42](https://github.com/Mitansh1309/yvi-mcp/pull/42) |
| SK-3 brain-ingest | 3/3 | URL, file and pasted text. [Day 9 results](../skills/brain-ingest/evals/results-D09.md) |
| SK-4 brain-refine | 3/3 after fix | Duplicate, broken link and inbox move. The subsequent vault refinement merged in PR #47. [Day 9 results](../skills/brain-refine/evals/results-D09.md) · [PR #47](https://github.com/Mitansh1309/yvi-mcp/pull/47) |
| SK-5 brain-query | 3/3 | Cited fact, unknown fact and ADR skeleton. [Day 9 results](../skills/brain-query/evals/results-D09.md) |

## Live workflow history

The DEP-1 inspection record reports public live smoke passes on 2026-11-29 (manual)
and 2026-11-30 (scheduled). The Day 6 signed-in likes read is recorded in ADR-0006.
The public smoke workflow runs separately from PR CI with a limit of five searches and
500 other units per run. [Inspection record](verification-by-inspection.md) ·
[Live workflow history](https://github.com/Mitansh1309/yvi-mcp/actions/workflows/live.yml) ·
[Signed-in check](adr/0006-liked-video-timestamp.md#live-check-day-6-2026-11-27)

On 2026-12-04 the live write test created a private playlist, inserted all 17 planned videos
and used 900 units, matching the estimate. Parth verified it on YouTube and removed it after
the test. The day's total on the test installation was 42 searches and 1,256 units. The
search total exceeded the 30-search Day 10 plan budget. The units stayed within the 3,000-unit
budget. [Day 10 write and quota results](https://github.com/Mitansh1309/yvi-mcp/blob/297f3289859609277ab70ac241ed00d298603f8d/docs/test-report-live.md#2-private-playlist-write-test-fr-5-fr-62)

## macOS fixture setup measurements

| Step | Measured time |
| --- | ---: |
| Locked dependency install with Git, uv and an existing uv cache | 8.79 s |
| MCP Python client startup and successful `get_video_details` for `LA000000001` | 1.62 s |

## Defects and remaining evidence

The [Day 9 defect log](defect-log.md) records 20 defects, with fix PRs and regression evidence.
Examples include concurrent playlist creation and replay (row 6), child-logger redaction
(row 13), and refusing analysis of expired plans (row 19). PR #51 adds the Day 10
empty-channel upload fix as defect 21. [Day 10 defect entry](https://github.com/Mitansh1309/yvi-mcp/blob/297f3289859609277ab70ac241ed00d298603f8d/docs/defect-log.md)

| Item | Day 10 status |
| --- | --- |
| Live cold-cache performance (NFR-PERF-2) | Channel similarity and recommendations missed the target. Parallel reads and re-measurement are open in [#52](https://github.com/Mitansh1309/yvi-mcp/issues/52). |
| Client interoperability (NFR-QUAL-5) | Awaiting Mitansh's matrix for Claude Desktop, MCP Inspector and Claude Code in `docs/interop-report.md`. |
| SK-2 standalone evaluation (SK-7, TQ-7) | Awaiting a recorded evaluation set. Automated checks are summarized above. |
| Documentation and process evidence | User guide pending merge (SE-7), Stage 1 and 2 review notes missing (SB-2), and seven historical PRs lack a recorded approval (NFR-BR-3). |

The table records gaps visible in the project evidence. The issue tracker has the current
triage state. [Inspection records](verification-by-inspection.md) ·
[Open GitHub issues](https://github.com/Mitansh1309/yvi-mcp/issues?q=is%3Aissue+is%3Aopen)
