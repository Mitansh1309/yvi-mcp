"""Auth-checking transport for fixture mode (FR-6.2, FR-6.3).

The live transport gets a bearer token for every user-scoped call, so sign-in problems surface there.
The fixture transport has no real tokens; this layer asks the (fixture) token manager for one anyway, so
``YVI_FIXTURE_AUTH`` = none | expired | readonly produces the same errors as the real API would.
"""

# Owner: PK, Day 4

from __future__ import annotations

from typing import Protocol

from yvi_mcp.providers.base import ApiCall, Transport


class TokenSource(Protocol):
    def access_token(self, level: str = "read") -> str: ...


class AuthCheckingTransport:
    def __init__(self, inner: Transport, token_manager: TokenSource) -> None:
        self.inner = inner
        self.token_manager = token_manager

    def send(self, call: ApiCall) -> dict:
        if call.user_scoped:
            self.token_manager.access_token("write" if call.http_method == "POST" else "read")
        return self.inner.send(call)
