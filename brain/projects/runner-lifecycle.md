---
title: Tool runner lifecycle
type: howto
date: 2026-11-20
author: MS
tags: [mcp, runner, quota, logging, errors]
requirements: [IR-4, IR-9, FR-7.3, TQ-6, NFR-QUAL-7, IR-19]
sources: ["docs/design.md", "docs/contracts.md"]
---
## Summary
- Every tool body is one line: `return run_tool(ctx, "<tool>", params, lambda: service(ctx, ...))`.
- `run_tool` first **estimates** the call's quota (`quota/estimator.py` table) and asks the **guard**; if any bucket would dip below its 10% reserve it raises `QUOTA_BUDGET_INSUFFICIENT` before a single request (FR-7.3, TQ-6).
- It then sets `runtime.current_call` (tool name, fresh `call_id`, `fresh` flag) so the quota and caching transports can tag every ledger row with the call that caused it.
- After the service returns, `result.quota` is filled from `ledger.usage_for_call(call_id)`: units, search calls, cache hits.
- Exactly one `tool_call` JSON log line is written per call, on stderr, with `tool`, `call_id`, `duration_ms`, `cache_hit`, `quota_units`, `quota_search`, `error_code` (NFR-QUAL-7, IR-19).
- Errors: a `YviError` becomes `ToolError(str(err))`, so the client sees `CODE: message Next step: hint` with `isError=true` (IR-4, IR-9). Anything unexpected becomes `UPSTREAM_ERROR: Unexpected internal error (ref <call_id>)`; the stack trace goes to the log only, and the ref lets a user point us at the exact log line.
- `YviFastMCP` (server/app.py) strips the SDK's "Error executing tool" prefix so that text reaches the client unchanged.

## Key facts
- `build_context(settings)` assembles provider → cache → quota → live/fixture once per process; tests inject a stub base transport.
- Logs are JSON, redacted (`ya29.`, `AIza…`, `1//`, `Bearer`, `key=`), and written through a handler that resolves `sys.stderr` at emit time.

## Related
[[0011-transport-chain]] [[mcp-basics]] [[youtube-quota-model]]
