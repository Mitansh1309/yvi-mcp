"""Budget guard: refuse over-budget work before any API call (docs/contracts.md B7; FR-7.3, TQ-6).

``QuotaGuard.require(estimate)`` raises ``QUOTA_EXCEEDED`` when a bucket the estimate needs was marked
exhausted by YouTube today (FR-7.5), and ``QUOTA_BUDGET_INSUFFICIENT`` when, for any bucket, the estimate
exceeds what is left today after the safety reserve. It never touches the transport.
"""

# Owner: PK, Day 3

from __future__ import annotations

from datetime import datetime, tzinfo

from yvi_mcp.config import QuotaConfig, Settings
from yvi_mcp.errors import ErrorCode, YviError
from yvi_mcp.providers.errors import QUOTA_HINT
from yvi_mcp.quota.estimator import Estimate
from yvi_mcp.quota.ledger import Ledger


def _plural(n: int, one: str, many: str) -> str:
    return f"{n:,} {one if n == 1 else many}"


def _amount(bucket: str, n: int) -> str:
    return _plural(n, "search", "searches") if bucket == "search" else _plural(n, "unit", "units")


def tz_abbreviation(moment: datetime) -> str:
    """Short zone name; Windows reports long names ("India Standard Time"), so use their initials."""
    name = moment.tzname() or ""
    return "".join(word[0] for word in name.split()) if " " in name else name


def format_local(moment: datetime, local_tz: tzinfo | None = None) -> str:
    local = moment.astimezone(local_tz) if local_tz else moment.astimezone()
    return f"{local:%H:%M} {tz_abbreviation(local)}".strip()


def _budget_hint(mode: str) -> str:
    """What the user can do; suggests fixture mode only to someone who is not already in it."""
    hint = "Wait for the daily reset or ask for fewer results"
    if mode == "fixture":
        budgets = "YVI_BUDGET_UNITS / YVI_BUDGET_SEARCH"
        return f"{hint}, or raise {budgets} in .env (fixture mode uses no real quota)."
    return f"{hint}, or use fixture mode (YVI_MODE=fixture)."


class QuotaGuard:
    def __init__(
        self,
        ledger: Ledger,
        config: QuotaConfig | None = None,
        settings: Settings | None = None,
        local_tz: tzinfo | None = None,
    ) -> None:
        self.ledger = ledger
        self.config = config or ledger.config
        self.settings = settings or ledger.settings
        self.local_tz = local_tz  # None = the machine's local time zone

    def require(self, estimate: Estimate) -> None:
        wanted = {"search": estimate.search, "units": estimate.units}
        self._refuse_exhausted(wanted)
        remaining = {bucket: self.ledger.remaining(bucket) for bucket in self.config.buckets}
        short = [b for b in self.config.buckets if wanted.get(b, 0) > remaining[b]]
        # In the units model a search estimate is already converted to units; a leftover search count
        # cannot be served by a bucket that does not exist.
        if estimate.search and "search" not in self.config.buckets:
            short.append("search")
        if not short:
            return

        cost_parts = [_amount(b, wanted[b]) for b in ("search", "units") if wanted.get(b)]
        left_parts = [_amount(b, remaining[b]) for b in ("search", "units") if b in remaining]
        resets = self.ledger.resets_at()
        message = (
            f"Estimated cost: {' + '.join(cost_parts) or '0 units'}. "
            f"Remaining today: {', '.join(left_parts)}. "
            f"Resets {format_local(resets, self.local_tz)}."
        )
        raise YviError(
            ErrorCode.QUOTA_BUDGET_INSUFFICIENT,
            message,
            hint=_budget_hint(self.settings.mode),
            details={
                "estimate": wanted,
                "remaining": remaining,
                "short_buckets": short,
                "resets_at": resets.isoformat(),
            },
        )

    def _refuse_exhausted(self, wanted: dict[str, int]) -> None:
        """FR-7.5: once YouTube has said a bucket's quota is used up, a tool that needs it fails fast with
        ``QUOTA_EXCEEDED``. A bigger local budget cannot help then, so the budget hint would be wrong."""
        for bucket in self.config.buckets:
            if wanted.get(bucket, 0) > 0 and self.ledger.is_exhausted(bucket):
                what = "search" if bucket == "search" else "unit"
                resets = self.ledger.resets_at()
                when = format_local(resets, self.local_tz)
                raise YviError(
                    ErrorCode.QUOTA_EXCEEDED,
                    f"Today's YouTube {what} quota is exhausted. Resets {when}.",
                    hint=QUOTA_HINT,
                    details={"bucket": bucket, "sent": False, "resets_at": resets.isoformat()},
                )
