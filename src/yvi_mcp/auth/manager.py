"""Token manager: sign-in, refresh, scopes, status, sign-out (FR-6.1 to FR-6.5, IR-13 to IR-15, CON-5).

``TokenManager`` handles the real Google sign-in; ``FixtureTokenManager`` simulates the four sign-in states
(``YVI_FIXTURE_AUTH`` = ok | none | expired | readonly) so every auth path is testable offline.
Token values are never returned by ``status()`` and never logged (NFR-SEC-1).
"""

# Owner: PK, Day 4

from __future__ import annotations

import json
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from datetime import UTC, datetime
from typing import Any

import httpx

from yvi_mcp.auth.oauth import SCOPE_READ, SCOPE_WRITE, require_client_secrets, run_consent
from yvi_mcp.auth.token_store import TokenStore, select_token_store
from yvi_mcp.config import Settings
from yvi_mcp.errors import ErrorCode, YviError
from yvi_mcp.providers.base import Clock, SystemClock
from yvi_mcp.providers.errors import network_error
from yvi_mcp.server.schemas import AuthStatus

REVOKE_URL = "https://oauth2.googleapis.com/revoke"
LOGIN_HINT = "Run: uv run yvi-mcp auth login"
WRITE_HINT = "Run: uv run yvi-mcp auth login --write"
EXPIRED_MESSAGE = "Sign-in expired (Testing-mode tokens last 7 days)."
FIXTURE_TOKEN = "TEST-fixture-token"  # noqa: S105 - fake value, allow-listed in .gitleaks.toml

# Fields kept from google.oauth2.credentials.Credentials.to_json(); the client secret is read from
# YVI_CLIENT_SECRETS when a refresh is needed, so it is not duplicated into the token store.
_TOKEN_FIELDS = ("token", "refresh_token", "token_uri", "client_id", "scopes", "expiry")

Consent = Callable[..., Any]


def _not_signed_in() -> YviError:
    return YviError(ErrorCode.AUTH_REQUIRED, "You are not signed in to YouTube.", hint=LOGIN_HINT)


def _expired() -> YviError:
    return YviError(ErrorCode.AUTH_REQUIRED, EXPIRED_MESSAGE, hint=LOGIN_HINT)


def _missing_write(reason: str = "") -> YviError:
    message = "Creating playlists needs permission to manage your YouTube account."
    return YviError(ErrorCode.INSUFFICIENT_SCOPE, f"{message} {reason}".strip(), hint=WRITE_HINT)


def _parse_expiry(value: str | None) -> datetime | None:
    if not value:
        return None
    parsed = datetime.fromisoformat(value.rstrip("Z"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _report_refusal(exc: YviError, hook: Callable[[], Any] | None) -> None:
    if hook is not None and exc.code is ErrorCode.AUTH_REQUIRED:
        hook()


class TokenManager:
    def __init__(
        self,
        settings: Settings,
        store: TokenStore | None = None,
        clock: Clock | None = None,
        *,
        consent: Consent = run_consent,
        http: httpx.Client | None = None,
    ) -> None:
        self.settings = settings
        self._store = store
        self.clock = clock or SystemClock()
        self._consent = consent
        self._http = http
        # Called when a sign-in is refused (missing, expired or revoked); build_context sets it to purge the
        # per-user cache, so personal data goes as soon as a revocation is detected (NFR-SEC-6).
        self.on_auth_refused: Callable[[], Any] | None = None

    @property
    def store(self) -> TokenStore:
        if self._store is None:  # chosen lazily: the keyring probe only runs when auth is actually used
            self._store = select_token_store(self.settings)
        return self._store

    # ---- reads

    def _data(self) -> dict | None:
        data = self.store.load()
        return data if data and (data.get("refresh_token") or data.get("token")) else None

    def status(self) -> AuthStatus:
        data = self._data()
        if data is None:
            return AuthStatus(mode=self.settings.mode, authorised=False, storage="none")
        return AuthStatus(
            mode=self.settings.mode,
            authorised=True,
            scopes=sorted(data.get("scopes") or []),
            has_channel=data.get("has_channel"),
            token_expiry=_parse_expiry(data.get("expiry")),
            storage=self.store.backend,
        )

    def access_token(self, level: str = "read") -> str:
        """A valid access token for ``level`` ("read" or "write"), refreshing it if needed (FR-6.3)."""
        try:
            return self._access_token(level)
        except YviError as exc:
            _report_refusal(exc, self.on_auth_refused)
            raise

    def _access_token(self, level: str) -> str:
        data = self._data()
        if data is None:
            raise _not_signed_in()
        scopes = set(data.get("scopes") or [])
        if level == "write" and SCOPE_WRITE not in scopes:
            raise _missing_write()
        if level != "write" and not scopes & {SCOPE_READ, SCOPE_WRITE}:
            raise _not_signed_in()

        creds = self._credentials(data)
        if not creds.valid:
            self._refresh(creds, data)
        return creds.token

    def _credentials(self, data: dict):
        from google.oauth2.credentials import Credentials

        info = {k: data[k] for k in _TOKEN_FIELDS if data.get(k) is not None}
        info.setdefault("token_uri", "https://oauth2.googleapis.com/token")
        if not info.get("refresh_token"):
            raise _expired()
        info["client_secret"] = self._client_secret(info.get("client_id"))
        return Credentials.from_authorized_user_info(info)

    def _client_secret(self, client_id: str | None) -> str:
        path = require_client_secrets(self.settings.client_secrets)
        raw = json.loads(path.read_text(encoding="utf-8"))
        section = raw.get("installed") or raw.get("web") or {}
        if client_id and section.get("client_id") != client_id:
            raise YviError(
                ErrorCode.AUTH_REQUIRED,
                "The saved sign-in belongs to a different OAuth client.",
                hint=LOGIN_HINT,
            )
        return section.get("client_secret", "")

    def _refresh(self, creds, data: dict) -> None:
        from google.auth.exceptions import RefreshError, TransportError
        from google.auth.transport.requests import Request

        try:
            creds.refresh(Request())
        except RefreshError:  # invalid_grant: revoked, or the 7-day Testing-mode expiry (CON-5)
            raise _expired() from None
        except TransportError:
            raise network_error("connection error") from None
        self._save(creds, data)

    # ---- writes

    def _save(self, creds, previous: dict | None = None, *, merge_scopes: bool = False) -> dict:
        raw = json.loads(creds.to_json())
        data = {k: raw[k] for k in _TOKEN_FIELDS if raw.get(k) is not None}
        if previous and "has_channel" in previous:
            data["has_channel"] = previous["has_channel"]
        if merge_scopes and previous:  # incremental consent keeps what was granted before (FR-6.2)
            data["scopes"] = sorted(set(previous.get("scopes") or []) | set(data.get("scopes") or []))
        self.store.save(data)
        return data

    def login(self, write: bool = False, *, show_url: bool = True, timeout_s: int = 120) -> AuthStatus:
        """Browser consent for youtube.readonly (and youtube with ``write``), then save (FR-6.1)."""
        scopes = [SCOPE_READ, SCOPE_WRITE] if write else [SCOPE_READ]
        creds = self._consent(self.settings.client_secrets, scopes, timeout_s, show_url=show_url)
        self._save(creds, self._data())
        return self.status()

    def set_has_channel(self, has_channel: bool | None) -> None:
        data = self.store.load()
        if data:
            data["has_channel"] = has_channel
            self.store.save(data)

    def ensure_write_scope(self, timeout_s: int = 120) -> None:
        """Ask for the write scope the first time a confirmed creation needs it (FR-6.2, incremental).

        Consent runs in a worker thread and is abandoned after ``timeout_s``. On success the newly granted
        scopes are merged with the existing ones and saved. Timeout, denial or a consent that comes back
        without the write scope all raise ``INSUFFICIENT_SCOPE`` with the ``auth login --write`` hint.
        """
        data = self._data()
        if data is None:
            raise _not_signed_in()
        if SCOPE_WRITE in (data.get("scopes") or []):
            return
        pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="yvi-consent")
        future = pool.submit(
            self._consent, self.settings.client_secrets, [SCOPE_READ, SCOPE_WRITE], timeout_s, show_url=False
        )
        try:
            creds = future.result(timeout=timeout_s)
        except FutureTimeout:
            raise _missing_write(f"No answer from the Google sign-in page within {timeout_s} s.") from None
        except YviError:
            raise _missing_write("Permission was not granted.") from None
        finally:
            pool.shutdown(wait=False, cancel_futures=True)
        granted = set(json.loads(creds.to_json()).get("scopes") or [])
        if SCOPE_WRITE not in granted:
            raise _missing_write("Permission was not granted.")
        self._save(creds, data, merge_scopes=True)

    def logout(self, purge: Callable[[], Any] | None = None) -> dict:
        """Revoke at Google, delete locally, purge per-user cache (FR-6.5, NFR-SEC-6)."""
        data = self.store.load()
        revoked = False
        if data:
            token = data.get("refresh_token") or data.get("token")
            try:
                client = self._http or httpx.Client(timeout=10)
                response = client.post(REVOKE_URL, data={"token": token})
                revoked = response.status_code == 200
            except httpx.HTTPError:
                revoked = False  # still delete locally; the token expires on its own
        self.store.delete()
        purged = purge() if purge else 0
        return {"had_token": bool(data), "revoked": revoked, "purged": purged}


class FixtureTokenManager:
    """Simulated sign-in for fixture mode, driven by ``YVI_FIXTURE_AUTH``."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.state = settings.fixture_auth
        self.on_auth_refused: Callable[[], Any] | None = None  # see TokenManager

    def status(self) -> AuthStatus:
        if self.state in ("none", "expired"):
            return AuthStatus(mode="fixture", authorised=False, storage="none")
        scopes = [SCOPE_READ] if self.state == "readonly" else [SCOPE_WRITE, SCOPE_READ]
        return AuthStatus(
            mode="fixture",
            authorised=True,
            scopes=sorted(scopes),
            has_channel=self.settings.fixture_user != "nochannel",
            storage="none",
        )

    def access_token(self, level: str = "read") -> str:
        try:
            return self._access_token(level)
        except YviError as exc:
            _report_refusal(exc, self.on_auth_refused)
            raise

    def _access_token(self, level: str) -> str:
        if self.state == "none":
            raise _not_signed_in()
        if self.state == "expired":
            raise _expired()
        if level == "write" and self.state == "readonly":
            raise _missing_write()
        return FIXTURE_TOKEN

    def ensure_write_scope(self, timeout_s: int = 120) -> None:
        self.access_token("write")

    def login(self, write: bool = False, **_: Any) -> AuthStatus:
        return self.status()

    def set_has_channel(self, has_channel: bool | None) -> None:
        pass

    def logout(self, purge: Callable[[], Any] | None = None) -> dict:
        return {"had_token": self.state != "none", "revoked": False, "purged": purge() if purge else 0}
