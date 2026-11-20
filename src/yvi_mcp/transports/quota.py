"""Quota-tracking transport (docs/contracts.md B6, B7; FR-7.1, FR-7.5).

Wraps the live or fixture transport. Before sending it fails fast if the method's bucket is exhausted
today; after sending it charges the ledger. Requests that reached YouTube are charged even when they fail,
because YouTube charges them too.
"""

# Owner: PK, Day 3

from __future__ import annotations

from yvi_mcp.config import QuotaConfig
from yvi_mcp.errors import ErrorCode, YviError
from yvi_mcp.providers.base import ApiCall, Transport
from yvi_mcp.providers.errors import QUOTA_HINT
from yvi_mcp.quota.costs import bucket_and_cost
from yvi_mcp.quota.ledger import Ledger


class QuotaTrackingTransport:
    def __init__(self, inner: Transport, ledger: Ledger, config: QuotaConfig | None = None) -> None:
        self.inner = inner
        self.ledger = ledger
        self.config = config or ledger.config

    def send(self, call: ApiCall) -> dict:
        bucket, cost = bucket_and_cost(call.api_method, self.config)
        if self.ledger.is_exhausted(bucket):  # FR-7.5: fail fast, no request
            what = "search" if bucket == "search" else "unit"
            raise YviError(
                ErrorCode.QUOTA_EXCEEDED,
                f"Today's YouTube {what} quota is exhausted.",
                hint=QUOTA_HINT,
                details={"bucket": bucket, "sent": False},
            )
        try:
            response = self.inner.send(call)
        except YviError as err:
            reached_youtube = "http_status" in err.details
            self.ledger.record(call.api_method, cost if reached_youtube else 0, bucket, err.code.value)
            if err.code is ErrorCode.QUOTA_EXCEEDED:
                self.ledger.mark_exhausted(bucket)
            raise
        self.ledger.record(call.api_method, cost, bucket, "ok")
        return response
