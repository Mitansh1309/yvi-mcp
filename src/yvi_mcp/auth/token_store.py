"""Where OAuth tokens live (IR-15, ADR-0002).

First choice is the OS credential store (``keyring``: Windows Credential Manager, macOS Keychain, Linux
Secret Service). Where none works (CI, headless Linux) tokens go to ``token.enc`` in the data directory,
encrypted with Fernet; the key is in ``token.key``. Both files are owner-only (0600) on POSIX.
Tokens are never stored in the repository and never logged.
"""

# Owner: PK, Day 4

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Protocol

from yvi_mcp.config import Settings

SERVICE = "yvi-mcp"
USER = "oauth"
KEY_FILE = "token.key"
TOKEN_FILE = "token.enc"  # noqa: S105 - a file name, not a secret


class TokenStore(Protocol):
    backend: str  # "keyring" | "file"

    def load(self) -> dict | None: ...

    def save(self, data: dict) -> None: ...

    def delete(self) -> None: ...


class KeyringTokenStore:
    backend = "keyring"

    def __init__(self, keyring_module=None) -> None:
        if keyring_module is None:
            import keyring as keyring_module
        self.keyring = keyring_module

    def load(self) -> dict | None:
        raw = self.keyring.get_password(SERVICE, USER)
        return json.loads(raw) if raw else None

    def save(self, data: dict) -> None:
        self.keyring.set_password(SERVICE, USER, json.dumps(data))

    def delete(self) -> None:
        try:
            self.keyring.delete_password(SERVICE, USER)
        except Exception:  # noqa: S110 - nothing stored is fine
            pass


def _owner_only(path: Path) -> None:
    if os.name == "posix":
        os.chmod(path, 0o600)


class FileTokenStore:
    """Fernet-encrypted fallback. Protects against casual disclosure, not against the same OS user."""

    backend = "file"

    def __init__(self, data_dir: Path) -> None:
        self.dir = Path(data_dir)
        self.key_path = self.dir / KEY_FILE
        self.token_path = self.dir / TOKEN_FILE

    def _fernet(self, create: bool):
        from cryptography.fernet import Fernet

        if not self.key_path.exists():
            if not create:
                return None
            self.dir.mkdir(parents=True, exist_ok=True)
            self.key_path.write_bytes(Fernet.generate_key())
            _owner_only(self.key_path)
        return Fernet(self.key_path.read_bytes())

    def load(self) -> dict | None:
        from cryptography.fernet import InvalidToken

        fernet = self._fernet(create=False)
        if fernet is None or not self.token_path.exists():
            return None
        try:
            return json.loads(fernet.decrypt(self.token_path.read_bytes()))
        except (InvalidToken, ValueError):
            return None  # corrupt or key changed: treat as signed out

    def save(self, data: dict) -> None:
        fernet = self._fernet(create=True)
        self.token_path.write_bytes(fernet.encrypt(json.dumps(data).encode("utf-8")))
        _owner_only(self.token_path)

    def delete(self) -> None:
        for path in (self.token_path, self.key_path):
            path.unlink(missing_ok=True)


def _keyring_works(keyring_module) -> bool:
    """Round-trip a throwaway value; any failure means no usable credential store."""
    probe = "probe"
    try:
        keyring_module.set_password(SERVICE, probe, "ok")
        ok = keyring_module.get_password(SERVICE, probe) == "ok"
        keyring_module.delete_password(SERVICE, probe)
        return ok
    except Exception:
        return False


def select_token_store(settings: Settings, keyring_module=None) -> TokenStore:
    if keyring_module is None:
        try:
            import keyring as keyring_module
        except Exception:  # pragma: no cover - keyring is a dependency
            return FileTokenStore(settings.data_dir)
    if _keyring_works(keyring_module):
        return KeyringTokenStore(keyring_module)
    return FileTokenStore(settings.data_dir)
