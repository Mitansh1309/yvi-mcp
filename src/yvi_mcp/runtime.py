"""Per-call runtime context (docs/contracts.md B6).

``server/runner.py`` sets ``current_call`` for every tool call. The quota and caching transports and the
logger read it to attribute API requests to the tool call that caused them. Outside a tool call (for
example in the CLI) it is ``None``.
"""

# Owner: MS, Day 1

import uuid
from contextvars import ContextVar
from dataclasses import dataclass, field


def new_call_id() -> str:
    """Return a fresh call id (uuid4 hex)."""
    return uuid.uuid4().hex


@dataclass(frozen=True)
class CallInfo:
    tool_name: str
    call_id: str = field(default_factory=new_call_id)
    fresh: bool = False  # True: skip cache reads for this call (FR-7.8)


current_call: ContextVar[CallInfo | None] = ContextVar("current_call", default=None)
