"""SQLite response cache (docs/contracts.md B7; FR-7.7, FR-7.8, CON-9, NFR-SEC-6).

Lives in the same SQLite file as the quota ledger. Each row is one API response body, keyed by a hash of
the API method, its parameters and whether it is per-user data. Keys never contain credentials: the API key
and access token are added by the live transport and are not part of ``ApiCall.params``; they are also
stripped here defensively.

Lifetimes (FR-7.7), each capped at 30 days (CON-9): public metadata 24 h, search 6 h, the category list
7 days, any per-user read 15 min.
"""

# Owner: PK, Day 5

from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Any

from yvi_mcp.config import Settings
from yvi_mcp.providers.base import Clock, SystemClock
from yvi_mcp.quota.ledger import connect

SCHEMA = """
CREATE TABLE IF NOT EXISTS cache(key TEXT PRIMARY KEY, api_method TEXT, user_scoped INTEGER, body TEXT,
  created_at TEXT, expires_at TEXT);
CREATE INDEX IF NOT EXISTS cache_expires ON cache(expires_at);
"""

MAX_TTL = timedelta(days=30)  # CON-9
USER_TTL = timedelta(minutes=15)
DEFAULT_TTL = timedelta(hours=24)
TTLS: dict[str, timedelta] = {
    "videos.list": timedelta(hours=24),
    "channels.list": timedelta(hours=24),
    "playlistItems.list": timedelta(hours=24),
    "search.list": timedelta(hours=6),
    "videoCategories.list": timedelta(days=7),
}

# Never part of a key, even if a caller passes them by mistake.
CREDENTIAL_PARAMS = frozenset({"key", "access_token", "oauth_token", "authorization"})


def make_key(api_method: str, params: Mapping[str, Any], user_scoped: bool) -> str:
    """``sha256(api_method + json.dumps(sorted params) + "user"|"public")`` without credential params."""
    clean = {k: v for k, v in params.items() if k.lower() not in CREDENTIAL_PARAMS}
    raw = api_method + json.dumps(clean, sort_keys=True, default=str) + ("user" if user_scoped else "public")
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def ttl_for(api_method: str, user_scoped: bool) -> timedelta:
    """Time-to-live for a response (FR-7.7), never more than 30 days (CON-9)."""
    ttl = USER_TTL if user_scoped else TTLS.get(api_method, DEFAULT_TTL)
    return min(ttl, MAX_TTL)


class CacheStore:
    def __init__(
        self, settings: Settings, clock: Clock | None = None, conn: sqlite3.Connection | None = None
    ) -> None:
        self.settings = settings
        self.clock = clock or SystemClock()
        self.conn = conn or connect(settings.data_dir)
        self._lock = threading.Lock()
        with self._lock:
            self.conn.executescript(SCHEMA)

    def _utcnow(self) -> datetime:
        """Stored times are UTC ISO strings, so they also compare correctly as text."""
        return self.clock.now().astimezone(UTC)

    def get(self, key: str) -> dict | None:
        """The cached body, or None if missing or expired (an expired row is deleted on read)."""
        row = self.conn.execute("SELECT body, expires_at FROM cache WHERE key = ?", (key,)).fetchone()
        if row is None:
            return None
        body, expires_at = row
        if datetime.fromisoformat(expires_at) <= self._utcnow():
            with self._lock:
                self.conn.execute("DELETE FROM cache WHERE key = ?", (key,))
            return None
        return json.loads(body)

    def put(
        self,
        key: str,
        api_method: str,
        user_scoped: bool,
        body: dict,
        ttl: timedelta | None = None,
    ) -> None:
        """Store ``body``; ``ttl`` defaults to :func:`ttl_for` and is capped at 30 days."""
        lifetime = min(ttl if ttl is not None else ttl_for(api_method, user_scoped), MAX_TTL)
        now = self._utcnow()
        with self._lock:
            self.conn.execute(
                "INSERT OR REPLACE INTO cache(key, api_method, user_scoped, body, created_at, expires_at)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (
                    key,
                    api_method,
                    1 if user_scoped else 0,
                    json.dumps(body),
                    now.isoformat(),
                    (now + lifetime).isoformat(),
                ),
            )

    def _delete(self, where: str = "", args: tuple = ()) -> int:
        with self._lock:
            cur = self.conn.execute(f"DELETE FROM cache {where}", args)  # noqa: S608 - fixed clauses only
        return max(cur.rowcount, 0)

    def purge_user_data(self) -> int:
        """Delete every per-user row (auth logout; FR-6.5, NFR-SEC-6). Returns rows removed."""
        return self._delete("WHERE user_scoped = 1")

    def purge_expired(self) -> int:
        """Delete rows past their expiry. Returns rows removed."""
        return self._delete("WHERE expires_at <= ?", (self._utcnow().isoformat(),))

    def clear(self) -> int:
        """Empty the cache. Returns rows removed."""
        return self._delete()

    def count(self) -> int:
        return int(self.conn.execute("SELECT COUNT(*) FROM cache").fetchone()[0])

    def close(self) -> None:
        self.conn.close()
