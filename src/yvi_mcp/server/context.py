"""Runtime wiring: ``AppContext`` and ``build_context`` (docs/contracts.md B6; ADR-0011, CON-8).

The transport chain is ``ApiYouTubeProvider(Caching(QuotaTracking(base)))`` where ``base`` is
``LiveTransport`` in live mode or ``FixtureTransport`` in fixture mode. The caching layer (PK, Day 5) shares
the ledger's SQLite connection.
"""

# Owner: MS, Day 3

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from functools import partial
from typing import Any

from yvi_mcp.auth.manager import FixtureTokenManager, TokenManager
from yvi_mcp.cache.store import CacheStore
from yvi_mcp.config import Settings, load_weights
from yvi_mcp.errors import YviError
from yvi_mcp.providers.api_provider import ApiYouTubeProvider
from yvi_mcp.providers.base import Clock, SystemClock, Transport, YouTubeProvider
from yvi_mcp.quota.estimator import Estimate, estimate
from yvi_mcp.quota.guard import QuotaGuard
from yvi_mcp.quota.ledger import Ledger
from yvi_mcp.services.plan_store import PlanStore
from yvi_mcp.transports.auth import AuthCheckingTransport
from yvi_mcp.transports.caching import CachingTransport
from yvi_mcp.transports.live import LiveTransport
from yvi_mcp.transports.quota import QuotaTrackingTransport

Estimator = Callable[[str, Mapping[str, Any]], Estimate]


@dataclass
class AppContext:
    settings: Settings
    clock: Clock
    provider: YouTubeProvider
    ledger: Ledger
    guard: QuotaGuard
    estimator: Estimator
    cache: CacheStore | None = None
    token_manager: Any = None  # TokenManager from Day 4
    plan_store: Any = None  # PlanStore from Day 5
    weights: dict = field(default_factory=dict)
    categories: dict[str, str] | None = None  # loaded lazily, one API call per process

    def category_name(self, category_id: str | None) -> str | None:
        """Category id → name, e.g. ``"27"`` → ``"Education"``. Loads the list once; None if unknown."""
        if category_id is None:
            return None
        if self.categories is None:
            try:
                found = self.provider.video_categories(self.settings.region)
                self.categories = {c.id: c.title for c in found}
            except YviError:
                return None  # retry on a later call rather than caching the failure
        return self.categories.get(category_id)


def fixture_transport(settings: Settings) -> Transport:
    """SS's simulated YouTube API (Day 3), over the packaged corpus."""
    from yvi_mcp.transports.fixture import FixtureTransport  # imported lazily: fixture mode only

    return FixtureTransport(profile=settings.fixture_user)


def build_token_manager(settings: Settings, clock: Clock) -> TokenManager | FixtureTokenManager:
    """Real Google sign-in in live mode; the simulated YVI_FIXTURE_AUTH states in fixture mode (PK, Day 4)."""
    if settings.mode == "fixture":
        return FixtureTokenManager(settings)
    return TokenManager(settings, clock=clock)


def build_context(
    settings: Settings,
    clock: Clock | None = None,
    *,
    base_transport: Transport | None = None,
    token_manager: Any = None,
) -> AppContext:
    """Assemble provider, transport chain, ledger, guard and estimator for ``settings.mode``.

    ``base_transport`` replaces the live/fixture transport at the bottom of the chain and
    ``token_manager`` the sign-in manager (tests only).
    """
    clock = clock or SystemClock()
    config = settings.quota_config()
    ledger = Ledger(settings, config, clock)
    token_manager = token_manager or build_token_manager(settings, clock)
    if base_transport is None:
        if settings.mode == "fixture":
            base_transport = AuthCheckingTransport(fixture_transport(settings), token_manager)
        else:
            base_transport = LiveTransport(settings, token_manager)
    cache = CacheStore(settings, clock, conn=ledger.conn)
    if hasattr(token_manager, "on_auth_refused"):  # a refused sign-in purges cached personal data (NFR-SEC-6)
        token_manager.on_auth_refused = cache.purge_user_data
    chain = CachingTransport(QuotaTrackingTransport(base_transport, ledger, config), cache, ledger, config)
    return AppContext(
        settings=settings,
        clock=clock,
        provider=ApiYouTubeProvider(chain, settings),
        ledger=ledger,
        guard=QuotaGuard(ledger, config, settings),
        estimator=partial(estimate, config=config),
        cache=cache,
        token_manager=token_manager,
        plan_store=PlanStore(settings, clock),
        weights=load_weights(),
    )
