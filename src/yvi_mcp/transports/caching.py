"""Caching transport (docs/contracts.md B6, B7; FR-7.7, FR-7.8, NFR-PERF-1).

Sits above ``QuotaTrackingTransport``. A GET whose response is cached is answered without touching YouTube or
quota; the hit is still written to the ledger with cost 0 so ``get_quota_status`` can count it. POST calls are
never cached, and a successful POST (a playlist write) clears the cached personal data, so the user's own
playlists are never shown stale after a change. ``fresh=True`` on the current tool call skips the read, but
the new response is still stored. Errors are never cached.
"""

# Owner: PK, Day 5 (write invalidation Day 6)

from __future__ import annotations

from yvi_mcp.cache.store import CacheStore, make_key
from yvi_mcp.config import QuotaConfig
from yvi_mcp.providers.base import ApiCall, Transport
from yvi_mcp.quota.costs import bucket_and_cost
from yvi_mcp.quota.ledger import Ledger
from yvi_mcp.runtime import current_call


class CachingTransport:
    def __init__(
        self, inner: Transport, store: CacheStore, ledger: Ledger, config: QuotaConfig | None = None
    ) -> None:
        self.inner = inner
        self.store = store
        self.ledger = ledger
        self.config = config or ledger.config

    def send(self, call: ApiCall) -> dict:
        if call.http_method.upper() != "GET":
            response = self.inner.send(call)
            self.store.purge_user_data()  # the user's data just changed; drop every per-user copy
            return response
        key = make_key(call.api_method, call.params, call.user_scoped)
        info = current_call.get()
        if not (info and info.fresh):
            cached = self.store.get(key)
            if cached is not None:
                bucket, _ = bucket_and_cost(call.api_method, self.config)
                self.ledger.record(call.api_method, 0, bucket, "cache_hit", cache_hit=True)
                return cached
        response = self.inner.send(call)
        self.store.put(key, call.api_method, call.user_scoped, response)
        return response
