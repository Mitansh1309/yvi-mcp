---
title: local-check skill, three-OS CI and the coverage gate
type: howto
date: 2026-11-29
author: MS
tags: [skills, ci, testing, coverage]
requirements: [SK-2, NFR-QUAL-2, NFR-QUAL-4]
sources: ["skills/local-check/SKILL.md", "https://modelcontextprotocol.io/docs/concepts/transports"]
---

## Summary

- `skills/local-check/scripts/local_check.py --mode fixture` runs five steps and prints a PASS/FAIL table:
  build (`uv sync --locked`), test (`uv run pytest -q`), start (`uv run yvi-mcp serve` over the MCP stdio
  client, then initialize), fetch (`get_video_details` for `LA000000001`) and stop. Exit code 0 or 1.
- It uses only `subprocess`, `time` and the MCP stdio client, so the same script runs on Windows, macOS and
  Linux. CI runs it in the `local-check` job on all three.
- The server is shut down by leaving the client session, even after a failed fetch. The SDK (1.30) kills the
  whole process tree: a Windows Job Object, or a process group on Unix.
- `stop` checks this independently. While the server runs, the script lists processes (`ps` or
  `Get-CimInstance Win32_Process`), keeps those below its own PID, and after shutdown waits up to 10 s for all of
  them to end. `uv run` starts `uv` → the `yvi-mcp` launcher → Python, so there are about five processes on
  Windows.
- Fixture mode uses a throwaway data dir, so a check never touches your cache, ledger or sign-in.
- `scripts/check_coverage.py` applies the B11 gates from `coverage.json`: 70% overall from Day 8, and 80% overall
  plus 90% for five critical modules from Day 9. The day comes from `--day` (`day_gate.py` passes it) or
  `YVI_GATE_DAY`, which CI's test job sets. **Raise `YVI_GATE_DAY` in `ci.yml` each day.**

## Key facts

- Coverage on Day 8 was 98.2% overall, and the five critical modules were at 100%, so the Day 9 gate already passes.
- anyio cancel scopes must nest: enter and exit the stdio session in the same `async with`. An earlier draft
  entered it inside a timeout scope and exited it outside, which breaks shutdown.
- The process lister is itself a child of the script while it runs, so `process_table()` removes the lister
  and its children from the table.

## Related

[[client-setup]] [[runner-lifecycle]] [[mcp-basics]] [[0005-stdio-only]] [[0012-branching-and-merge]]
