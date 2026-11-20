"""Quota costs per API method and bucket (docs/contracts.md B3, B7; FR-7.1, CON-3).

In the ``buckets`` model ``search.list`` charges 1 call to bucket ``search`` and everything else charges its
unit cost to ``units``. In the ``units`` model everything charges ``units`` and ``search.list`` costs 100.
"""

# Owner: PK, Day 3

from yvi_mcp.config import QuotaConfig, load_quota_config

SEARCH_METHOD = "search.list"

__all__ = ["QuotaConfig", "bucket_and_cost", "load_quota_config", "SEARCH_METHOD"]


def bucket_and_cost(api_method: str, config: QuotaConfig | None = None) -> tuple[str, int]:
    """Return ``(bucket, cost)`` charged for one call to ``api_method``."""
    config = config or load_quota_config()
    if config.model == "buckets" and api_method == SEARCH_METHOD:
        return "search", 1
    try:
        return "units", config.costs[api_method]
    except KeyError:
        raise ValueError(f"No quota cost configured for {api_method!r} in quota.toml") from None
