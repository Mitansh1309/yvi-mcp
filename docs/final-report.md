# YVI-MCP

**Software Engineering Course Report**

YouTube Video Intelligence MCP Server · Release **v1.0.0** · **5 December 2026**

## 1. Project summary

**Team** Mitansh Shringi, Parth Kapoor, Shaurya Singh and Shrivathsan. [Project repository](https://github.com/Mitansh1309/yvi-mcp) · [v1.0.0 release](https://github.com/Mitansh1309/yvi-mcp/releases/tag/v1.0.0)

### Problem

A student building an hour-long study playlist has to find relevant videos, check their lengths and languages, compare channels and decide what fits. YouTube activity can help personalize those choices, but the underlying information is spread across videos, subscriptions and saved playlists. The project brings that information into one conversation and gives users a preview they can check before creating a playlist. [Software requirements](srs/SRS_YVI-MCP_v1.0.docx)

### What we built

YVI-MCP is a Python server for the Model Context Protocol (MCP). An MCP client calls tools to resolve YouTube references, find similar videos and channels, recommend videos, analyse engagement, and plan playlists. The server returns structured results and gives reasons for rankings. It uses the official YouTube Data API in live mode and a synthetic corpus in fixture mode. Playlist creation is a separate operation that requires explicit confirmation. [README](../README.md)

### Outcome

| Release metric | Recorded result |
| --- | --- |
| Product | v1.0.0 with 13 tools, 6 resources including templates, 2 prompts and 5 packaged skills |
| Acceptance | 164 requirements with evidence links, 157 verified and 7 partial |
| Release checks | 13 of 13 passed in release mode |
| Confirmed live write | One private playlist with all 17 planned videos inserted |

The assessment used both repeatable fixture tests and live demonstrations. Fixtures let the team verify exact outputs and error handling. Live runs exposed latency, metadata and client limitations that fixtures could not represent fully. The report records those limitations alongside the delivered features. [Day 11 release record](daily/day-11.md) · [Acceptance checklist](acceptance.md)

---

## 2. Scope and functional requirements

Each status below describes the implemented feature. The acceptance checklist tracks individual requirements and records partial evidence for specific performance, setup and process requirements. This lets a reader separate a working tool from a performance target that remains open. [Traceability matrix](traceability.md)

| ID | Feature | Status | Evidence |
| --- | --- | --- | --- |
| FR-1 | Find similar videos | Done | Live seed lookup and ranked results with reasons. [Interop](interop-report.md#matrix) |
| FR-2 | Find similar channels | Done | Live channel lookup and ranking using recent upload profiles. [Interop](interop-report.md#matrix) |
| FR-3 | Recommend videos | Done | Personalized results with real activity in Inspector and Claude Code. [Interop](interop-report.md#matrix) |
| FR-4 | Analyse engagement | Done | Activity breakdown and time comparisons. Fully cold live run took 10.3 s. [Live report](test-report-live.md) |
| FR-5 | Plan, create and analyse playlists | Done | Fixture confirmation tests and a 17-item private live write. [Live write test](test-report-live.md#2-private-playlist-write-test-fr-5-fr-62) |
| FR-6 | Authenticate and manage scopes | Done | Read scope on sign-in, separate write consent, expiry and logout checks. [Security review](security-review.md) |
| FR-7 | Track quota and cache responses | Done | Per-call quota tracking, cache-hit checks and pre-request refusals. [Test report](test-report.md) |
| FR-8 | Resolve and look up metadata | Done | Video and channel details, reference resolution and searchable metadata. [Tool reference](tool-reference.md) |

### What a complete workflow looks like

A user can ask for a one-hour linear algebra playlist in English with each video under ten minutes. The server gathers candidates and returns a plan with the selected videos, exact total duration, constraint checks and quota estimate. The user reviews the plan and decides whether to proceed. Only a confirmed plan can reach the write operation, and a successful creation returns the playlist link and the number of items inserted. [User guide](user-guide.md)

### Acceptance boundary

The release includes a live path and an offline fixture path. Client support varies for resources, prompts and confirmation dialogs, so the team tested each interface explicitly. The release record identifies seven partial acceptance items. The live latency misses and client limitations are discussed on the final page. [Acceptance checklist](acceptance.md) · [Release record](daily/day-11.md)

---

## 3. Architecture and key design decisions

**Request path** MCP client → stdio → tool handler → service → YouTube provider → cache, quota and selected transport. [Architecture](architecture.md)

### Separation of responsibilities

Tool handlers validate requests and format structured responses. Services implement ranking, engagement analysis and playlist selection. The provider converts YouTube-shaped responses into project models. In live mode, the transport calls the real API. In fixture mode, the same tools and services receive responses drawn from deterministic synthetic data. Because the switch happens below the services, tests exercise production ranking and planning logic against repeatable inputs. [Design](design.md) · [Fixture decision](adr/0010-synthetic-fixtures.md)

### Ranking and personalization

Video similarity searches for candidates and can add recent uploads from the seed channel, with an overall cap of 150 candidates. It computes TF-IDF from metadata and ranks candidates using five contributions: **75% text similarity, 10% language match, 5% category match, 5% topic overlap and 5% duration similarity**. Channel similarity also uses upload-level information such as category mix and typical duration. Recommendations weight likes, subscriptions and saved items over time, and engagement reports the date basis of its trends because YouTube exposes a video's publication date as a proxy for when it was liked. [Algorithms](algorithms.md) · [Timestamp decision](adr/0006-liked-video-timestamp.md)

### Playlist planning and safety

The planner filters candidates and searches for a high-relevance subset within the requested duration and video count. It rounds durations into ten-second units for selection, then checks the reconstructed plan in exact seconds. The resulting preview includes checks and a creation estimate. Confirmation happens through a client form when supported or through a short-lived token bound to the plan. The creation path also checks quota and write scope. [Algorithms](algorithms.md) · [Confirmation decision](adr/0007-mcp-revision-and-confirmation.md)

### Reproducible data

Shaurya's corpus generator builds topic-specific synthetic videos, channels, upload playlists and signed-in profiles. It includes cases such as short videos, private resources and missing metadata. Fixed dates and a seeded random generator make the JSON reproducible. This made a failing fixture test easier for another team member to repeat while keeping real account activity out of the fixture data. [Corpus generator](../scripts/make_corpus.py) · [Corpus design note](../brain/projects/synthetic-corpus-design.md)

---

## 4. Testing and quality of AI-assisted code

The team used the same review and test gates for AI-assisted changes as for the rest of the code. Requirements are mapped to tests or inspection records. Unit tests check parsers and scoring. Integration tests cover the provider, cache and quota paths. End-to-end tests call tools through MCP. Security tests verify confirmation, redaction, validation and the permitted write path. [Test plan](test-plan.md) · [Security review](security-review.md)

| Checkpoint | Result | What it shows |
| --- | --- | --- |
| Day 10 fixture gate | 1,133 tests passed. 98.50% combined coverage | Repeatable verification of the feature baseline |
| Day 11 fixture rehearsal | 1,141 tests passed. All five local-check steps passed | Build, tests, stdio boot, lookup and clean shutdown |
| Release gate | 13 of 13 checks passed. 98.4% overall coverage and 100% across the five critical modules | Checks on the Day 11 release candidate |
| Live smoke and write | 6 live smoke tests passed. Private playlist created with 17 of 17 videos for 900 units | Public API operation and confirmed write evidence |

### Tests that changed a decision

A ranking regression check enforces all five signals and a minimum text weight. Playlist creation tests check that refusing confirmation writes nothing and that repeating a completed plan does not create another playlist. A Day 11 review then found that the cache purge ran for errors seen by the transport, while recommendations and engagement could detect revocation earlier in their sign-in check. The release fix moved coverage to that earlier path and added regression tests. [Calibration PR](https://github.com/Mitansh1309/yvi-mcp/pull/38) · [Defect log](defect-log.md) · [Release fixes](https://github.com/Mitansh1309/yvi-mcp/pull/56)

### Fixture and live performance

On the Day 10 machine, fixture similarity scoring and playlist selection for 200 candidates took 5 ms and 41 ms respectively. Live tests exposed a different bottleneck: dozens of sequential provider requests. Live similar-video p95 was 3.0 s, while similar-channel and recommendation p95s were 14.9 s and 14.3 s. A separate fully cold engagement call took 10.3 s against a 15 s target. The fixture suite demonstrated bounded local work, and the live suite measured the cost of remote calls. [Test report](test-report.md) · [Live measurements](test-report-live.md)

---

## 5. Agent skills and second brain

### Five skills and their role

| Skill | Purpose | Recorded evidence |
| --- | --- | --- |
| video-to-playlist | Guide the user from a seed video through preview, confirmation and analysis | 5 of 5 cases passed after fixing a stop condition |
| local-check | Run the build, tests, stdio boot, fixture lookup and shutdown | Automated checks and Day 11 fixture rehearsal |
| brain-ingest | Capture a URL, file or pasted text as a source note | 3 of 3 evaluation cases passed |
| brain-refine | Organize the vault and repair links | 3 of 3 cases passed after a link repair fix |
| brain-query | Answer from the vault with links to supporting notes | 3 of 3 evaluation cases passed |

The second brain keeps implementation decisions, review findings and skill evaluations alongside the repository. The confirmation walkthrough traces FR-5.9 from the SRS to the confirmation note, ADR-0007, code, tests and PRs. It shows both how the design was chosen and where the decision is verified. A standalone evaluation set for local-check remains a partial evidence item. [Skills guide](skills.md) · [FR-5.9 walkthrough](demo-trace-fr5.md)

## 6. AI-assisted development

### Case 1 - Ranking calibration

The initial unconstrained search favored an almost single-signal ranking. A reviewer noticed that zero duration and language weights defeated the intended behavior. AI assistance helped implement the constrained search and summarize the held-out comparison. The human review supplied the criterion that all five features stay active. The resulting fixture nDCG@10 rose from **0.8883 to 0.9113**, a gain of **0.0230**. The team recorded the changed weights and limits of the synthetic evaluation in an ADR. [Calibration decision](adr/0004-similarity-weights.md)

### Case 2 - Live benchmark review

AI assistance helped reproduce the smoke script's engagement timing issue with fixture data. The call followed recommendations and reused cached responses. The script also graded it using the 10-second threshold for a different set of tools. The team checked the requirement and used Parth's separately measured cold engagement result for the live report. This case illustrates why a timing needs a cache state, a sample size and the correct target beside it. [Live report](test-report-live.md)

---

## 7. Team process and contributions

### Contributions

| Member | Primary ownership and examples | Non-merge commits |
| --- | --- | ---: |
| Mitansh Shringi | MCP server integration, CI and release. Wired tools and generated references, documented interop and published v1.0.0. | 70 |
| Parth Kapoor | Live transport, OAuth, quota, cache and security. Ran live tests and produced the release security sign-off. | 67 |
| Shaurya Singh | Fixture transport and corpus, similarity, recommendations and engagement. Calibrated ranking and produced the acceptance evidence. | 38 |
| Shrivathsan | Lookup and curation, playlist workflows, skills and the vault. Produced the user guide and Stage 4 requirement trace. | 42 |

Counts come from `git shortlog -sn --no-merges` on `main` at `e986977`. They describe Git activity. The ownership column captures design, review, testing and rehearsal work that commit counts cannot represent well. [Development plan](development-plan.md) · [Retrospective](../brain/reviews/retrospective.md)

### How integration worked

The team agreed on tool signatures, error codes and shared interfaces early. That let a service owner and a tool owner develop against the same contract. Changes that supplied an interface generally merged before changes that consumed it. Pull requests provided a record of review decisions. For example, the Day 8 calibration review led to minimum weights for every signal, and the Day 11 acceptance review found the earlier auth-check path that needed the revocation fix. [Contracts](contracts.md) · [Day 11 update](daily/day-11.md)

## 8. Challenges and responses

- **Technical.** Duration rounding hid combinations that met the exact bounds. The planner added an item-count dimension and checks the exact duration of the selected set.
- **Coordination.** Multiple PRs changed the generated traceability matrix. The team regenerated it from the merged tests and evidence records when conflicts arose.
- **AI-related.** A plausible calibration result optimized the synthetic metric while dropping useful signals. Review checked the weights against feature requirements and compared performance across held-out splits.

A process exception was a direct documentation push. The retrospective recommends putting documentation through the same PR process and generating shared evidence after merges. [Stage 3 review](../brain/reviews/stage-3-review.md) · [Retrospective](../brain/reviews/retrospective.md)

---

## 9. Learnings and individual reflections

### Individual lessons from the work

- **Mitansh.** Test against multiple MCP clients early. A client can discover tools and still handle resources, prompts or confirmation differently. The interop matrix made those differences explicit.
- **Parth.** Measure provider calls alongside local execution. The live tests showed how request count and cache state affect latency, and the review made cache purging part of the acceptance path.
- **Shaurya.** Use deterministic fixture data to test rankings against expectations. A better aggregate score is valuable when the ranking still honors the signals users depend on and the result can be reproduced.
- **Shrivathsan.** Test the complete curation flow, including refusal and exact constraints. The playlist walkthrough showed how a skill, confirmation behavior and selection checks fit together.

These lessons are drawn from the recorded project work and review notes. [Stage 4 review](../brain/reviews/stage-4-review.md) · [Team retrospective](../brain/reviews/retrospective.md)

## 10. Limitations and future work

| Gap | Next step |
| --- | --- |
| Channel similarity and recommendation p95 exceed 10 s live | Parallelize independent reads while preserving per-call quota accounting, then re-measure. [Issue #52](https://github.com/Mitansh1309/yvi-mcp/issues/52) |
| Metadata can rank re-uploads highly or pass a misleading channel language to the planner | Improve deduplication, add a relevance floor, and evaluate language signals using labeled live examples. [Interop findings](interop-report.md#findings) |
| Some clients start a fresh server for every command | Demonstrate confirmation in one persistent session. Plans live in memory and expire after 15 minutes. [Confirmation ADR](adr/0007-mcp-revision-and-confirmation.md) |
| Full timed Claude Desktop setup and a standalone local-check evaluation remain partial | Record the actual setup time and a formal skill evaluation. [Inspection records](verification-by-inspection.md) |

### Conclusion

YVI-MCP delivered an explainable YouTube workflow from metadata lookup to confirmed playlist creation. The project’s strongest evidence is the combination of deterministic fixture runs, real API verification, documented defects and per-requirement traceability. The remaining work is concentrated in cold live latency, metadata quality and completeness of acceptance evidence. The tagged release and its packaged skills provide a reproducible baseline for that work. [Release v1.0.0](https://github.com/Mitansh1309/yvi-mcp/releases/tag/v1.0.0) · [Release record](daily/day-11.md)
