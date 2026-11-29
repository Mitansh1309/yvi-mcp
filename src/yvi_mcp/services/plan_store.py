"""In-memory plan store with single-use confirmation tokens (FR-5.7, docs/contracts.md B9).

A plan is created by ``plan_playlist`` and consumed by ``create_playlist``. Each plan gets a ``plan_id`` and a
confirmation token that expires after ``settings.plan_ttl_minutes``, can be used once, and is bound to a hash
of the plan content, so it stops working if the plan changes. Nothing is persisted: plans live per process.
"""

# Owner: SH, Day 5

from __future__ import annotations

import hashlib
import json
import secrets
import threading
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any, Literal

from yvi_mcp.errors import ErrorCode, YviError

if TYPE_CHECKING:
    from yvi_mcp.config import Settings
    from yvi_mcp.providers.base import Clock

type PlanState = Literal[
    "planned",
    "confirmed",
    "creating",
    "created",
    "partially_created",
    "failed",
    "cancelled",
    "expired",
]

PLAN_STATES: tuple[str, ...] = (
    "planned",
    "confirmed",
    "creating",
    "created",
    "partially_created",
    "failed",
    "cancelled",
    "expired",
)
DEFAULT_PRIVACY = "private"
_HINT = "call plan_playlist again"


@dataclass
class Plan:
    """A playlist plan. ``items`` are ``PlanItem`` models; ``constraints`` the interpreted constraints."""

    id: str = ""
    token: str = ""
    hash: str = ""
    constraints: Any = None
    items: list[Any] = field(default_factory=list)
    state: PlanState = "planned"
    expires_at: datetime | None = None
    playlist_id: str | None = None
    result: Any = None

    @property
    def video_ids(self) -> list[str]:
        return [item.video.id for item in self.items]

    @property
    def title(self) -> str | None:
        return getattr(self.constraints, "title", None)


def tokens_match(given: str, expected: str) -> bool:
    """Constant-time comparison of UTF-8 bytes (``compare_digest`` rejects non-ASCII ``str``)."""
    return secrets.compare_digest(given.encode("utf-8"), expected.encode("utf-8"))


def plan_hash(video_ids: list[str], title: str | None, privacy: str = DEFAULT_PRIVACY) -> str:
    """``sha256`` over the canonical JSON of ``[video ids], title, privacy``."""
    canonical = json.dumps([list(video_ids), title, privacy], separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class PlanStore:
    """Plans by id, per process. Tokens are single-use and expire after ``settings.plan_ttl_minutes``."""

    def __init__(self, settings: Settings, clock: Clock) -> None:
        self.settings = settings
        self.clock = clock
        self._plans: dict[str, Plan] = {}
        self._used: set[str] = set()
        self._results: dict[str, Any] = {}
        self._lock = threading.Lock()
        self._active: set[str] = set()

    def create(self, plan: Plan) -> tuple[str, str]:
        """Store ``plan`` as ``planned`` and return ``(plan_id, token)``."""
        plan.id = uuid.uuid4().hex
        plan.token = secrets.token_urlsafe(24)
        plan.hash = plan_hash(plan.video_ids, plan.title)
        plan.state = "planned"
        plan.expires_at = self.clock.now() + timedelta(minutes=self.settings.plan_ttl_minutes)
        self._plans[plan.id] = plan
        return plan.id, plan.token

    def get(self, plan_id: str) -> Plan | None:
        """The plan, or None if unknown. An unconfirmed plan past ``expires_at`` becomes ``expired``."""
        plan = self._plans.get(plan_id)
        if plan is not None and plan.state == "planned" and self._is_expired(plan):
            plan.state = "expired"
        return plan

    def validate(self, plan_id: str, token: str | None) -> Plan:
        """The plan if ``token`` is valid for it, else ``CONFIRMATION_REQUIRED``.

        Valid means: the plan exists, the token matches and is unused, the plan is not expired or cancelled,
        and the plan content still matches the hash the token was issued for.
        """
        plan = self.get(plan_id)
        if plan is None:
            raise self._refuse("plan not found")
        if not token or not tokens_match(token, plan.token):
            raise self._refuse("confirmation token does not match this plan")
        if token in self._used:
            raise self._refuse("confirmation token has already been used")
        if plan.state == "expired" or self._is_expired(plan):
            raise self._refuse("plan has expired")
        if plan.state == "cancelled":
            raise self._refuse("plan was cancelled")
        if plan.state not in ("planned", "confirmed"):
            raise self._refuse(f"plan is {plan.state}")
        if plan_hash(plan.video_ids, plan.title) != plan.hash:
            raise self._refuse("plan changed after the token was issued")
        return plan

    @contextmanager
    def exclusive(self, plan_id: str) -> Iterator[None]:
        """Let one ``create_playlist`` call at a time work on ``plan_id`` (FR-5.12).

        Tool calls run in worker threads, so two calls with the same token could both pass ``validate``
        before either spends the token, and both write a playlist. The second call is refused at once
        instead of waiting: its retry then replays the first call's stored result.
        """
        with self._lock:
            if plan_id in self._active:
                raise YviError(
                    ErrorCode.CONFIRMATION_REQUIRED,
                    "this plan is already being created by another call",
                    hint="wait, then retry with the same confirmation_token to get the result",
                )
            self._active.add(plan_id)
        try:
            yield
        finally:
            with self._lock:
                self._active.discard(plan_id)

    def mark_used(self, plan_id: str) -> None:
        """Spend the plan's token (called at the first write attempt, not if the quota pre-check fails)."""
        plan = self._require(plan_id)
        self._used.add(plan.token)

    def unmark_used(self, plan_id: str) -> None:
        """Give the token back when nothing was written (CHANNEL_REQUIRED leaves the plan valid, FR-5.13)."""
        self._used.discard(self._require(plan_id).token)

    def is_used(self, plan_id: str) -> bool:
        return self._require(plan_id).token in self._used

    def cancel(self, plan_id: str) -> None:
        self.set_state(plan_id, "cancelled")

    def set_state(self, plan_id: str, state: PlanState) -> None:
        if state not in PLAN_STATES:
            raise ValueError(f"unknown plan state: {state!r}")
        self._require(plan_id).state = state

    def store_result(self, token: str, result: Any) -> None:
        """Remember the create result for ``token`` so a retry replays it (FR-5.12)."""
        self._results[token] = result
        for plan in self._plans.values():
            if plan.token == token:
                plan.result = result

    def result_for(self, token: str | None) -> Any:
        """The stored create result for ``token``, or None."""
        return self._results.get(token) if token else None

    def _require(self, plan_id: str) -> Plan:
        plan = self._plans.get(plan_id)
        if plan is None:
            raise self._refuse("plan not found")
        return plan

    def _is_expired(self, plan: Plan) -> bool:
        return plan.expires_at is not None and self.clock.now() >= plan.expires_at

    @staticmethod
    def _refuse(message: str) -> YviError:
        return YviError(ErrorCode.CONFIRMATION_REQUIRED, message, hint=_HINT)
