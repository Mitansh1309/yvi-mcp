"""SQLite quota ledger (docs/contracts.md B7; FR-7.1, FR-7.4, FR-7.5, FR-7.6, AS-6).

One row per API request (cache hits included, with cost 0), attributed to the tool call that caused it via
``runtime.current_call``. The quota day is the calendar date in America/Los_Angeles, where YouTube resets.
"""

# Owner: PK, Day 3

from __future__ import annotations

import sqlite3
import threading
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from yvi_mcp.config import QuotaConfig, Settings
from yvi_mcp.providers.base import Clock, SystemClock
from yvi_mcp.runtime import current_call

DB_NAME = "yvi.sqlite3"
SEARCH_UNIT_EQUIVALENT = 100  # used only to rank "most expensive" calls across buckets

SCHEMA = """
CREATE TABLE IF NOT EXISTS ledger(
  id INTEGER PRIMARY KEY, ts TEXT, quota_day TEXT, api_method TEXT, bucket TEXT,
  cost INTEGER, tool_name TEXT, call_id TEXT, outcome TEXT, cache_hit INTEGER);
CREATE TABLE IF NOT EXISTS bucket_state(
  quota_day TEXT, bucket TEXT, exhausted INTEGER, PRIMARY KEY(quota_day, bucket));
CREATE INDEX IF NOT EXISTS ledger_day ON ledger(quota_day);
CREATE INDEX IF NOT EXISTS ledger_call ON ledger(call_id);
"""


def connect(data_dir: Path) -> sqlite3.Connection:
    """Open (and create) the shared SQLite file in WAL mode. Also used by the cache store."""
    data_dir.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(data_dir / DB_NAME, check_same_thread=False, isolation_level=None)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=5000")
    return conn


class Ledger:
    def __init__(
        self,
        settings: Settings,
        config: QuotaConfig | None = None,
        clock: Clock | None = None,
        conn: sqlite3.Connection | None = None,
    ) -> None:
        self.settings = settings
        self.config = config or settings.quota_config()
        self.clock = clock or SystemClock()
        self.tz = ZoneInfo(self.config.timezone)
        self.conn = conn or connect(settings.data_dir)
        self._lock = threading.Lock()
        with self._lock:
            self.conn.executescript(SCHEMA)

    # ---- time

    def quota_day(self, at: datetime | None = None) -> str:
        """Calendar date in the quota timezone (America/Los_Angeles)."""
        return (at or self.clock.now()).astimezone(self.tz).date().isoformat()

    def resets_at(self) -> datetime:
        """Next midnight in the quota timezone, returned in UTC."""
        local_now = self.clock.now().astimezone(self.tz)
        next_day: date = local_now.date() + timedelta(days=1)
        return datetime.combine(next_day, time(0), tzinfo=self.tz).astimezone(ZoneInfo("UTC"))

    # ---- writes

    def record(
        self,
        api_method: str,
        cost: int,
        bucket: str,
        outcome: str,
        cache_hit: bool = False,
        *,
        tool_name: str | None = None,
        call_id: str | None = None,
    ) -> None:
        info = current_call.get()
        now = self.clock.now()
        with self._lock:
            self.conn.execute(
                "INSERT INTO ledger(ts, quota_day, api_method, bucket, cost, tool_name, call_id, outcome,"
                " cache_hit) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    now.isoformat(),
                    self.quota_day(now),
                    api_method,
                    bucket,
                    int(cost),
                    tool_name or (info.tool_name if info else None),
                    call_id or (info.call_id if info else None),
                    outcome,
                    1 if cache_hit else 0,
                ),
            )

    def mark_exhausted(self, bucket: str) -> None:
        with self._lock:
            self.conn.execute(
                "INSERT OR REPLACE INTO bucket_state(quota_day, bucket, exhausted) VALUES (?, ?, 1)",
                (self.quota_day(), bucket),
            )

    # ---- reads

    def is_exhausted(self, bucket: str) -> bool:
        row = self.conn.execute(
            "SELECT exhausted FROM bucket_state WHERE quota_day = ? AND bucket = ?",
            (self.quota_day(), bucket),
        ).fetchone()
        return bool(row and row[0])

    def usage(self, day: str | None = None) -> dict[str, int]:
        """Units used per bucket on ``day`` (default today). Every configured bucket is present."""
        rows = self.conn.execute(
            "SELECT bucket, COALESCE(SUM(cost), 0) FROM ledger WHERE quota_day = ? GROUP BY bucket",
            (day or self.quota_day(),),
        ).fetchall()
        used = dict.fromkeys(self.config.buckets, 0)
        used.update({bucket: int(total) for bucket, total in rows})
        return used

    def budget(self, bucket: str) -> int:
        return self.settings.budgets(self.config)[bucket]

    def reserved(self, bucket: str) -> int:
        """Safety reserve kept back from the bucket's budget (FR-7.3, default 10%, rounded down)."""
        return self.budget(bucket) * self.config.reserve_percent // 100

    def remaining(self, bucket: str) -> int:
        """Budget left today after the reserve; 0 if the bucket is exhausted."""
        if self.is_exhausted(bucket):
            return 0
        used = self.usage().get(bucket, 0)
        return max(0, self.budget(bucket) - self.reserved(bucket) - used)

    def usage_for_call(self, call_id: str) -> dict[str, int]:
        """Totals for one tool call: ``units``, ``search_calls``, ``cache_hits`` (for ToolResult.quota)."""
        rows = self.conn.execute(
            "SELECT bucket, COALESCE(SUM(cost), 0), COALESCE(SUM(cache_hit), 0) FROM ledger"
            " WHERE call_id = ? GROUP BY bucket",
            (call_id,),
        ).fetchall()
        totals = {"units": 0, "search_calls": 0, "cache_hits": 0}
        for bucket, cost, hits in rows:
            totals["search_calls" if bucket == "search" else "units"] += int(cost)
            totals["cache_hits"] += int(hits)
        return totals

    def top_calls(self, n: int = 5) -> list[dict]:
        """The ``n`` most expensive tool calls today (FR-7.6), searches weighted as 100 units for ordering."""
        rows = self.conn.execute(
            "SELECT call_id, MAX(tool_name),"
            " COALESCE(SUM(CASE WHEN bucket = 'search' THEN 0 ELSE cost END), 0),"
            " COALESCE(SUM(CASE WHEN bucket = 'search' THEN cost ELSE 0 END), 0)"
            " FROM ledger WHERE quota_day = ? AND call_id IS NOT NULL GROUP BY call_id",
            (self.quota_day(),),
        ).fetchall()
        calls = [
            {"tool_name": tool or "", "call_id": call_id, "units": int(units), "search_calls": int(search)}
            for call_id, tool, units, search in rows
        ]
        calls.sort(key=lambda c: (-(c["units"] + SEARCH_UNIT_EQUIVALENT * c["search_calls"]), c["call_id"]))
        return calls[: max(0, n)]

    def close(self) -> None:
        self.conn.close()
