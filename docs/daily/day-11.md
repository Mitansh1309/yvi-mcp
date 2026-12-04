# Day 11 – Release v1.0.0 and Stage 4 rehearsal

Fri 4 Dec 2026, released Sat 5 Dec 2026 · Phase 5 Release · Gatekeeper MS

## Individual updates

**MS – v1.0.0 released** ([#56](https://github.com/Mitansh1309/yvi-mcp/pull/56)). Version 1.0.0 with the
changelog (added, security, fixed, known limitations). The release gate passes 13/13 in release mode. Its dependency
audit now checks `uv.lock`; before, it audited pip-audit's own environment (defect 23). #56 also closes the gap
Shaurya found in the NFR-SEC-6 purge: every refused sign-in now deletes cached personal data, including the ones a
tool detects before calling YouTube (defect 24). Tag `v1.0.0`, GitHub Release with the five skill zips.

**PK – Security signed off** ([#55](https://github.com/Mitansh1309/yvi-mcp/pull/55)). Results:
- gitleaks over the full history of every branch found 0 leaks;
- the team's real API key and OAuth client values appear in no git object;
- pip-audit on the locked dependencies found 0 vulnerabilities;
- the security suite passes 58 of 58;
- `live.yml` on `main` was green ([run](https://github.com/Mitansh1309/yvi-mcp/actions/runs/47392736279));
- the Cloud Console shows the API key restricted to YouTube Data API v3 and the OAuth app in Testing.

The review found that personal cache rows survived a revoked sign-in, and fixed it (defect 22).
Evidence: `docs/security-review.md`.

**SS – Acceptance complete** ([#54](https://github.com/Mitansh1309/yvi-mcp/pull/54)). `docs/acceptance.md` ticks
every SRS ID with an evidence link. The traceability check shows 0 uncovered requirements. Every Stage 4 demo command
ran once in fixture mode. The acceptance run found defect 24.

**SH – Story told** ([#57](https://github.com/Mitansh1309/yvi-mcp/pull/57)). `docs/demo-trace-fr5.md` walks FR-5.9
from the SRS to `[[confirmation-ux]]`, ADR-0007, the code, the elicitation tests and the PRs. The Stage 4 review and
the retrospective are in `brain/reviews/`, and the brain-query demo question is prepared.

## Gate result

`uv run python scripts/day_gate.py --day 11 --release` on `d11/ms-release` (`7548b7e`, before the final merges):

| check                 | result | seconds |
|-----------------------|--------|---------|
| uv lock --check       | PASS   |     0.0 |
| ruff check            | PASS   |     0.1 |
| ruff format --check   | PASS   |     0.1 |
| pytest                | PASS   |   139.8 |
| check_coverage.py     | PASS   |     0.2 |
| validate_brain.py     | PASS   |     0.3 |
| validate_skills.py    | PASS   |     0.2 |
| validate_adrs.py      | PASS   |     0.2 |
| make_corpus.py        | PASS   |     0.3 |
| gen_tool_reference.py | PASS   |     1.3 |
| gen_traceability.py   | PASS   |     1.9 |
| pip-audit             | PASS   |     5.8 |
| package_skills.py     | PASS   |     0.2 |

PASS: 0 failed, 0 skipped. Coverage 98.4% overall, 100% on the five critical modules. The final `main` (`531fc88`)
was verified by CI on the merge and on the `v1.0.0` tag.

Final checklist:

- **Release:** tag `v1.0.0` pushed; GitHub Release published with `dist/skills/*.zip`.
- **Acceptance:** all 164 SRS IDs ticked with evidence. 157 are verified; 7 are partial and recorded in
  [traceability.md](../traceability.md): CON-10, NFR-BR-3, SB-2, SK-7, TQ-7, NFR-PERF-2 (#52) and NFR-QUAL-6.
- **Security:** `docs/security-review.md` signed off on 2026-12-04, and `live.yml` is green.
- **Brain:** the Stage 4 review and retrospective are merged.
- **Commits:** every member has a branch, and commits on it, for 10 or 11 of the 11 days (`dNN/<code>-*`).
- **Demo rehearsal (Appendix D5):** run by the whole team after the release; any issue found becomes a follow-up issue.
- **Stage 4 milestone:** the repository has no milestones; stages were tracked with the day-gate issues and these
  reports.

## Project update

YVI-MCP 1.0.0 is complete. The server delivers the five core features from the brief: similar videos, similar
channels, recommendations, engagement analysis and confirmed playlist creation. It adds sign-in, quota control,
caching and reference resolution, through 13 tools, 6 resources and 2 prompts. Five Agent Skills ship with recorded
evaluations. Every SRS requirement traces to tests or a documented inspection. CI enforces linting, coverage,
security scanning, the validators and the three-OS check, and the real API is tested weekly within a fixed budget.
The known limitations are listed in the changelog.
