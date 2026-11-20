# ADR-0012: Branching, reviews and merge strategy

## Status

Accepted, 2026-11-20.

## Context

CON-10 and NFR-BR-3 require GitHub issues, pull requests with at least one human review, and CI on every PR. SB-6
and the Day 11 check ("commits on ≥9 of 11 days") need each member's individual commits to stay visible in history.
Four people work in parallel on daily task blocks with fixed merge orders, and some days one person integrates code
another person merges the same afternoon.

## Decision

- **Protected `main`**: pull request required, 1 approval, required checks `lint`, `test`, `validators`, `secrets`;
  no direct or force pushes.
- **One branch per task block**: `dNN/<code>-<slug>` (e.g. `d03/pk-transport-quota`).
- **Conventional Commits with requirement IDs**: `feat(quota): budget guard [FR-7.3]`.
- **Merge with "Create a merge commit"**, never squash or rebase-merge, so every author's commits survive. Delete the
  branch after merging.
- **Daily merge order** is fixed in the plan; producers whose code is integrated the same day open their PR by
  15:00. Anyone merging after a PR that touched the same file runs `git pull --rebase origin main` first.
- **Contract changes** go in a PR labelled `contract`, approved by MS, merged before other PRs that day.
- **Day gate**: after the day's merges the gatekeeper runs `scripts/day_gate.py`, records the result in a gate
  issue and the daily report, and pushes tag `day-NN`.

## Consequences

- `git log --author` and `git shortlog` show each member's contribution, which the traceability script and the
  Stage 4 review rely on.
- History has merge commits; `git log --first-parent main` gives the per-PR view.
- `pyproject.toml`/`uv.lock` conflicts are resolved by keeping both dependency lists and re-running `uv lock`.
- A slipped producer PR turns the integration into a next-morning carry-over instead of blocking the day.

## Brain sources

[[runner-lifecycle]]
