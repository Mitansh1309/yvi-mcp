# ADR-0001: Language, environment and MCP SDK

## Status

Accepted, 2026-11-19. Resolves TBD-1 (with ADR-0007 for the protocol revision).

## Context

The SRS leaves the implementation language, runtime and MCP SDK open (TBD-1, DEP-2). The team has 11 days, four
people, and builds with AI coding assistants. The server must run unmodified on Windows, macOS and Linux
(NFR-QUAL-4), keep dependencies pinned and auditable (NFR-SEC-7), and have an official MCP SDK that supports tools
with output schemas, resources, prompts and elicitation (IR-1, IR-7, FR-5.9).

## Decision

- **Python 3.12** (`requires-python = ">=3.12,<3.13"`): every member knows it, it has an official MCP SDK, and
  `numpy`, `pydantic` and `httpx` cover selection maths, models and HTTP.
- **uv** for environments and dependency locking. `uv.lock` is committed and CI runs `uv sync --locked`.
- **MCP Python SDK v1**, pinned `mcp[cli]>=1.27,<2`, using the high-level `FastMCP` API. The lock file currently
  resolves to `mcp` 1.30.0. The 2.x line is a major rework; most examples and AI assistants still target v1, so
  migration is future work.
- **pydantic v2 / pydantic-settings** for models and configuration, **typer** for the CLI, **platformdirs** for
  per-OS data directories.

## Consequences

- Type hints drive tool input schemas, and pydantic return types give output schemas and structured content for
  free (IR-1).
- `<2` stops an accidental major upgrade; if `ImportError: cannot import name 'FastMCP'` appears, 2.x was installed
  (troubleshooting entry in the plan, D7).
- Python start-up keeps `initialize` well under the 3 s budget (NFR-PERF-5).
- One language for the server, scripts, validators and tests keeps CI simple.

## Brain sources

[[mcp-python-sdk-v1-vs-v2]] [[mcp-basics]]
