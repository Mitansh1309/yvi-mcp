"""Upper-bound quota estimate per tool call (docs/contracts.md B7; FR-7.2, NFR-PERF-6).

``estimate`` is called by the runner before any API request, so the guard can refuse over-budget work.
In the ``units`` model search calls are converted to units (100 each, from quota.toml).
"""

# Owner: PK, Day 3

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from yvi_mcp.config import QuotaConfig, load_quota_config
from yvi_mcp.quota.costs import SEARCH_METHOD


@dataclass(frozen=True)
class Estimate:
    units: int = 0
    search: int = 0


def _count(value: Any) -> int:
    if isinstance(value, int):
        return max(0, value)
    if isinstance(value, list | tuple | set):
        return len(value)
    return 0


def _raw(tool_name: str, params: Mapping[str, Any]) -> tuple[int, int]:
    """(search calls, units) from the B7 table."""
    if tool_name == "resolve_input":
        return (1 if "/c/" in str(params.get("ref", "")) else 0), 1
    if tool_name == "get_video_details":
        return 0, math.ceil(_count(params.get("refs", [])) / 50) + 1
    if tool_name == "get_channel_details":
        return 0, 3 + math.ceil(_count(params.get("recent_uploads", 10)) / 50)
    if tool_name == "create_playlist":
        if params.get("replay") or params.get("refused"):  # replay of a stored result, or a refusal
            return 0, 0  # before any request: nothing is written or read (FR-5.12, NFR-QUAL-7)
        return 0, 50 + 50 * _count(params.get("items", 0))
    table = {
        "search_videos": (1, 2),
        "find_similar_videos": (3, 10),
        "find_similar_channels": (3, 60),
        "recommend_videos": (3, 40),
        "analyse_engagement": (0, 50),
        "plan_playlist": (5, 20),
        "analyse_playlist": (0, 3),
        "get_quota_status": (0, 0),
        "auth_status": (0, 0),
    }
    if tool_name not in table:
        raise ValueError(f"No quota estimate defined for tool {tool_name!r}")
    return table[tool_name]


def estimate(
    tool_name: str, params: Mapping[str, Any] | None = None, config: QuotaConfig | None = None
) -> Estimate:
    """Upper bound on the quota a tool call can use. ``create_playlist`` takes ``params["items"]`` (count)
    and ``params["replay"]`` / ``params["refused"]`` (a retry of a finished plan, or a refusal; both free)."""
    config = config or load_quota_config()
    search, units = _raw(tool_name, params or {})
    if config.model == "units":
        return Estimate(units=units + search * config.costs[SEARCH_METHOD], search=0)
    return Estimate(units=units, search=search)
