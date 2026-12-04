# YVI-MCP software engineering project report

## 1. Cover and summary

The YVI-MCP team is Mitansh Shringi, Parth Kapoor, Shaurya Singh and Shrivathsan. Finding related videos, understanding personal viewing activity and assembling a playlist that meets duration and language constraints are separate, time-consuming tasks on YouTube. We built an MCP server that uses the official YouTube Data API to support those tasks from a conversational client. It explains rankings and previews playlist plans before asking the user to confirm creation. [Project repository](https://github.com/Mitansh1309/yvi-mcp)

## 2. Scope and functional requirement status

At the feature level, the status is **FR-1 Done** (similar videos), **FR-2 Done** (similar channels), **FR-3 Done** (personalized recommendations), **FR-4 Done** (engagement analysis), **FR-5 Done** (playlist planning, confirmed creation and analysis), **FR-6 Done** (OAuth and scope handling), **FR-7 Done** (quota and cache controls), and **FR-8 Done** (lookup and search). The live write test created a private playlist with 17 of 17 items at the estimated cost of 900 units. Section 10 records remaining performance and client limitations. [Traceability](traceability.md) · [Live test report](https://github.com/Mitansh1309/yvi-mcp/pull/51)

## 3. Architecture and key design decisions

The Python MCP server separates tool handlers, service logic and the YouTube provider. Production and fixture transports share the provider interface, so the MCP workflow can run offline against controlled data. Ranking uses configurable TF-IDF and metadata features that give users reasons for each result. The planner uses a duration-bounded selection algorithm and checks the total in exact seconds before presenting the plan. Playlist creation is a separate confirmed operation with quota and scope checks before any write. [Architecture](architecture.md) · [Design](design.md)

## 4. Testing and quality of AI-assisted code

The Day 10 fixture gate passed 1,133 tests with 98.50% combined statement and branch coverage and 100% coverage in all five critical modules. Unit tests verify calculations and parsing, integration tests exercise the provider and quota paths, and end-to-end tests call tools through MCP. We checked the revised ranking calibration with a regression test that rejects weights that disable a feature or drop text below its minimum. Security and negative-path tests cover failures such as over-budget requests, malformed input and credential leakage in logs. [Test report](https://github.com/Mitansh1309/yvi-mcp/pull/49) · [Calibration PR](https://github.com/Mitansh1309/yvi-mcp/pull/38)

## 5. Agent skills and second brain

The five skills are video-to-playlist, local-check, brain-ingest, brain-refine and brain-query. Video-to-playlist guides the lookup, planning and confirmation sequence. Local-check runs development checks. The brain skills capture evidence, repair and organize notes, and retrieve answers with references. Brain notes preserve decisions and review findings alongside the code, including the ranking calibration and playlist safety rules. Four skills have recorded evaluations covering 14 cases after fixes. Local-check has automated test and CI evidence. [Skills](../skills/) · [Second brain](../brain/)

## 6. AI-assisted development

We used AI assistance for two tasks that required checking the output against evidence. During ranking calibration, a reviewer identified that the unconstrained fit could give length and language zero weight. We used the assistant to revise the grid, retain all five signals and document held-out results. The constrained configuration improved mean fixture nDCG@10 from 0.8883 to 0.9113. During the live benchmark review, we used AI assistance to reproduce two smoke-script problems with fixtures. Engagement reused cached responses, and the output applied a 10-second threshold to a tool with a 15-second requirement. Human review determined which requirement applied, and Parth's separately measured cold run supplied the live result. [Calibration decision](adr/0004-similarity-weights.md) · [Live verification](https://github.com/Mitansh1309/yvi-mcp/pull/51)

## 7. Team process and contributions

Mitansh led MCP integration, CI and documentation. Parth owned the YouTube provider, OAuth, quota, caching and live verification. Shaurya owned the fixture transport, ranking, recommendations and engagement. Shrivathsan owned curation, playlist workflows, skills and the second brain. The team's PR reviews exposed problems at module boundaries before integration. The calibration review, for example, led us to keep all ranking signals active after the initial grid favored a single feature. On main at commit `c497305`, the non-merge commit counts were Mitansh 53, Parth 50, Shaurya 31 and Shrivathsan 34. [Development plan](development-plan.md) · [Calibration review](https://github.com/Mitansh1309/yvi-mcp/pull/38)

## 8. Challenges

A technical challenge was keeping duration-constrained selection accurate when rounding candidate durations for the planner. The fix tracked item counts during selection and rechecked the chosen set in exact seconds. A coordination challenge was sequencing dependent changes across services and tools, which the team handled by merging provider and service changes before the tools that consumed them. The AI-related challenge was checking that a plausible optimization still met the requirement. The ranking review caught a synthetic-corpus optimum that discarded useful signals and changed substantially across seed splits. [Stage 3 review](../brain/reviews/stage-3-review.md) · [Calibration decision](adr/0004-similarity-weights.md)

## 9. Learnings and individual reflections

Mitansh's MCP integration work illustrates the importance of verifying the same server through different clients. Parth's live verification shows how provider round trips can dominate latency even when local computation is fast. Shaurya's calibration work shows why a ranking improvement should preserve the required signals and be checked on held-out inputs. Shrivathsan's planner and skill work shows why exact boundary checks and clear stop conditions matter when a workflow can lead to an external write. [Stage 3 review](../brain/reviews/stage-3-review.md) · [Interoperability report](https://github.com/Mitansh1309/yvi-mcp/blob/567fc296f8e780d7265467f0c4b0f11eca6fb381/docs/interop-report.md)

## 10. Limitations and future work

Live cold-cache p95 was 14.9 s for similar channels and 14.3 s for recommendations, both above the 10 s target. Parallel reads with preserved per-call quota accounting and a repeat benchmark are tracked in issue #52. Client testing also found that separate headless invocations cannot carry a playlist preview into the confirmation step. Ranking and curation still depend on metadata quality, and the client evaluation found cases where playlists included short or off-topic clips to reach the requested duration. A relevance floor and better language signals would improve those plans. [Performance follow-up](https://github.com/Mitansh1309/yvi-mcp/issues/52) · [Interoperability findings](https://github.com/Mitansh1309/yvi-mcp/blob/567fc296f8e780d7265467f0c4b0f11eca6fb381/docs/interop-report.md#findings)
