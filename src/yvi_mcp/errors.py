"""Error codes and the single exception type used across the server (docs/contracts.md B4, IR-4, IR-9).

Every raised ``YviError`` carries a non-empty ``hint`` telling the user what to do next.
``server/runner.py`` turns it into an MCP ``ToolError`` so the client sees ``isError=true``.
"""

# Owner: MS, Day 1

from enum import Enum


class ErrorCode(str, Enum):  # noqa: UP042 - exact form fixed by docs/contracts.md B4
    INVALID_INPUT = "INVALID_INPUT"
    NOT_FOUND = "NOT_FOUND"
    UNAVAILABLE = "UNAVAILABLE"
    AUTH_REQUIRED = "AUTH_REQUIRED"
    INSUFFICIENT_SCOPE = "INSUFFICIENT_SCOPE"
    CHANNEL_REQUIRED = "CHANNEL_REQUIRED"
    QUOTA_BUDGET_INSUFFICIENT = "QUOTA_BUDGET_INSUFFICIENT"
    QUOTA_EXCEEDED = "QUOTA_EXCEEDED"
    RATE_LIMITED = "RATE_LIMITED"
    CONFIRMATION_REQUIRED = "CONFIRMATION_REQUIRED"
    CONSTRAINTS_UNSATISFIABLE = "CONSTRAINTS_UNSATISFIABLE"
    UPSTREAM_ERROR = "UPSTREAM_ERROR"


class YviError(Exception):
    """A user-facing error with a code, a message and a next-step hint."""

    def __init__(
        self,
        code: ErrorCode,
        message: str,
        hint: str = "",
        details: dict | None = None,
        api_reason: str | None = None,
    ) -> None:
        super().__init__(message)
        self.code = ErrorCode(code)
        self.message = message
        self.hint = hint
        self.details = details or {}
        self.api_reason = api_reason

    def __str__(self) -> str:  # exact format, shown to users (IR-4)
        return f"{self.code.value}: {self.message}" + (f" Next step: {self.hint}" if self.hint else "")

    def __repr__(self) -> str:
        return f"YviError(code={self.code.value!r}, message={self.message!r}, api_reason={self.api_reason!r})"
