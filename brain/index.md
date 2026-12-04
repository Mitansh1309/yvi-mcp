# YVI-MCP second brain

Entry point to the team vault. Every note is linked from here. Folders follow PARA: `inbox/`, `projects/`, `areas/`,
`resources/`, `archive/`; new notes use `templates/note.md` and are added with the `brain-ingest` skill.

## Project

- [[yvi-mcp]]: project map of content
- [[project-statement-summary]]: scope, features and ownership
- [[failure-modes]]: how each platform failure reaches the user, and the tests that prove it

## Requirements

- [[project-statement-summary]]: FR-1 to FR-8 and SK-1 in one page
- The full list of IDs is in `docs/srs/requirements.txt`.

## Features

- [[fr1-similarity]]: similar video ranking and explanations (FR-1)
- [[calibration-results]]: Day 8 calibration of the similarity weights
- [[fr2-channel-similarity]]: similar channel profiles and ranking (FR-2)
- [[fr3-recommendations]]: personalised recommendations from likes, subscriptions and playlists (FR-3)
- [[fr4-engagement]]: engagement analytics, trends and period comparison (FR-4)
- [[fr5-constraint-grammar]]: how playlist requests are parsed into constraints (FR-5.1, FR-5.2)
- [[fr5-selection-algorithm]]: candidates, filters, relevance and knapsack selection (FR-5.3 to FR-5.5)
- [[fr5-plan-lifecycle]]: plan preview, checks, states and confirmation tokens (FR-5.6, FR-5.7)
- [[fr5-creation-safety]]: the only write path and its safety rules (FR-5.8 to FR-5.13)
- [[confirmation-ux]]: confirming a playlist by elicitation or token
- [[fr8-lookup]]: resolving references, video and channel details, filtered search (FR-8)

## Platform and design

- [[runner-lifecycle]]: what happens on every tool call
- [[tool-descriptions]]: writing tool descriptions for LLM clients
- [[fixture-transport]]: the simulated YouTube API and fault injection
- [[synthetic-corpus-design]]: how the fixture corpus is generated
- [[cache-policy]]: response cache lifetimes and purging
- [[oauth-flow]]: sign-in, scopes and incremental write access
- [[client-setup]]: connecting Claude Desktop, Claude Code and the Inspector

## Skills

- [[sk1-skill-design]]: the video-to-playlist skill and playlist analysis (SK-1)
- [[skill-testing]]: how skills are tested in code and in a real client

## Testing and CI

- [[test-strategy]]: Stage 3 test strategy
- [[local-check]]: the local-check skill, three-OS CI and the coverage gate
- [[traceability]]: the requirement matrix, inspection records and the coverage gate

## Decisions (ADRs)

- [[0001-language-and-sdk]]: language, environment and MCP SDK
- [[0002-token-storage]]: token storage
- [[0003-sqlite-store]]: SQLite for the cache and quota ledger
- [[0004-similarity-weights]]: default similarity weights
- [[0005-stdio-only]]: stdio transport only in release 1.0
- [[0006-liked-video-timestamp]]: liked-video timestamp
- [[0007-mcp-revision-and-confirmation]]: MCP revision and the confirmation mechanism
- [[0008-interop-clients]]: clients used for interoperability testing
- [[0009-quota-model]]: quota model
- [[0010-synthetic-fixtures]]: synthetic fixtures
- [[0011-transport-chain]]: layered transport chain
- [[0012-branching-and-merge]]: branching, reviews and merge strategy
- [[mcp-python-sdk-v1-vs-v2]]: why the v1 SDK is pinned

## Resources

- [[mcp-basics]]
- [[mcp-elicitation]]
- [[youtube-quota-model]]
- [[oauth-testing-mode]]
- [[youtube-api-methods]]
- [[youtube-error-reasons]]: API error reasons and how they map to our error codes
- [[liked-videos-order]]: order of liked videos from the API (TBD-6)
- [[live-test-policy]]
- [[tfidf-cosine]]
- [[agent-skills-format]]
- [[para-method]]
- [[sdlc-and-second-brain]]

## Summaries

- [[tool-catalogue]]: every tool, resource and prompt (links to docs/tool-reference.md)
- [[algorithms]]: ranking, engagement and playlist formulas with worked examples (links to docs/algorithms.md)

## Reviews

- [[security-review]]: Day 8 security suite and the two findings it fixed
- [[sk1-eval-d08]]: video-to-playlist evaluation in Claude Desktop, 5/5
- [[stage-3-review]]: Stage 3 (testing and CI): what was built, what failed, lessons and metrics
- [[docs-review]]: Day 10 review of the user guide, skills guide and vault (per-author note counts)
- [[stage-4-review]]: Stage 4 (review and demo): live evidence, open items, the brain-query demo question
- [[retrospective]]: what went well and what to change over Days 1–11, with project metrics
- [[live-verification]]: Day 10 live run: performance against the 10 s target, private playlist write test, logout
- [[interop-findings]]: Day 10 run on Claude Desktop, MCP Inspector and Claude Code: what each client offers, and what we fixed

## Documentation (outside the vault)

- `docs/user-guide.md`: example conversations, confirmation, privacy, quota and troubleshooting
- `docs/skills.md`: installing and using the five skills
- `docs/demo-trace-fr5.md`: FR-5.9 followed from the SRS to notes, ADR, code, tests and PRs
- `README.md`: install, client setup, live mode and sign-in

## AI sessions

- [[ai-session-d02-architecture]]
- [[ai-session-d03-retry-backoff]]
- [[ai-session-d04-oauth]]
