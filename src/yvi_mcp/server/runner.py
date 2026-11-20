"""The tool runner: one lifecycle for every tool call (docs/contracts.md B4, B8; IR-4, IR-9, TQ-6).

``run_tool(ctx, tool_name, params, fn)``:
1. estimate the quota the call can use and ``guard.require`` it — before any API request (FR-7.3, TQ-6);
2. set ``current_call`` so transports attribute every request to this call;
3. run ``fn`` and time it;
4. fill ``result.quota`` from the ledger rows for this call id;
5. log exactly one ``tool_call`` event;
6. turn a ``YviError`` into ``ToolError(str(err))`` and anything else into ``UPSTREAM_ERROR`` with a
   reference, keeping the stack trace in the log only.
"""

# Owner: MS, Day 3

from __future__ import annotations

import logging
import time
from collections.abc import Callable, Mapping
from typing import Any

from mcp.server.fastmcp.exceptions import ToolError

from yvi_mcp.errors import ErrorCode, YviError
from yvi_mcp.logging_setup import LOGGER_NAME, log_event
from yvi_mcp.runtime import CallInfo, current_call
from yvi_mcp.server.context import AppContext
from yvi_mcp.server.schemas import QuotaUsage, ToolResult

logger = logging.getLogger(f"{LOGGER_NAME}.runner")


def internal_error_text(call_id: str) -> str:
    return (
        f"{ErrorCode.UPSTREAM_ERROR.value}: Unexpected internal error (ref {call_id}). "
        "Next step: retry, or report the ref."
    )


def run_tool[R: ToolResult](
    ctx: AppContext, tool_name: str, params: Mapping[str, Any], fn: Callable[[], R]
) -> R:
    call = CallInfo(tool_name=tool_name, fresh=bool(params.get("fresh", False)))
    token = current_call.set(call)
    started = time.perf_counter()
    error_code: str | None = None
    try:
        ctx.guard.require(ctx.estimator(tool_name, params))
        result = fn()
        usage = ctx.ledger.usage_for_call(call.call_id)
        result.quota = QuotaUsage(**usage)
        return result
    except YviError as err:
        error_code = err.code.value
        raise ToolError(str(err)) from err
    except ToolError:
        error_code = ErrorCode.UPSTREAM_ERROR.value
        raise
    except Exception as exc:
        error_code = ErrorCode.UPSTREAM_ERROR.value
        logger.error(
            "unexpected error in %s",
            tool_name,
            exc_info=exc,
            extra={"tool": tool_name, "call_id": call.call_id},
        )
        raise ToolError(internal_error_text(call.call_id)) from exc
    finally:
        current_call.reset(token)
        usage = ctx.ledger.usage_for_call(call.call_id)
        log_event(
            logger,
            "tool_call",
            level=logging.WARNING if error_code else logging.INFO,
            tool=tool_name,
            call_id=call.call_id,
            duration_ms=round((time.perf_counter() - started) * 1000, 1),
            cache_hit=usage["cache_hits"] > 0,
            quota_units=usage["units"],
            quota_search=usage["search_calls"],
            error_code=error_code,
        )
