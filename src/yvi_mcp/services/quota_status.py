"""Quota status for the ``get_quota_status`` tool and the ``yvi://quota/status`` resource (FR-7.6).

Reports, per bucket, the daily limit, the configured budget, what was used today, the safety reserve and
what is left; when the quota resets (midnight Pacific) in UTC and in the user's local time; and the five most
expensive tool calls today. Reading the ledger costs no quota.
"""

# Owner: MS, Day 4

from __future__ import annotations

from datetime import tzinfo

from yvi_mcp.server.context import AppContext
from yvi_mcp.server.schemas import BucketStatus, QuotaStatus, TopCall


def get_quota_status(ctx: AppContext, local_tz: tzinfo | None = None) -> QuotaStatus:
    """``local_tz`` defaults to the machine's time zone (IST for the team)."""
    ledger = ctx.ledger
    config = ledger.config
    used = ledger.usage()
    buckets = [
        BucketStatus(
            name=bucket,
            limit=config.limits[bucket],
            budget=ledger.budget(bucket),
            used=used.get(bucket, 0),
            reserved=ledger.reserved(bucket),
            remaining=ledger.remaining(bucket),
            exhausted=ledger.is_exhausted(bucket),
        )
        for bucket in config.buckets
    ]
    resets = ledger.resets_at()
    return QuotaStatus(
        model=config.model,
        buckets=buckets,
        resets_at_utc=resets,
        resets_at_local=resets.astimezone(local_tz) if local_tz else resets.astimezone(),
        top_calls=[TopCall(**call) for call in ledger.top_calls(5)],
    )
