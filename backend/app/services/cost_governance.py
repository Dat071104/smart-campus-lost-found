"""Cost-governance gate invoked before every AI provider call.

Checks (in order, cheapest first):
  1. Per-IP rate limit
  2. Access-code gate
  3. Per-user daily quota  (uses per-code daily_call_quota with fallback to
     the global AI_QUOTA_PER_USER_DAILY setting)
  4. Global budget circuit-breaker

Fails CLOSED: every stop returns the deterministic fallback reason code,
never 500, never blocks publish. If the store or DB raises unexpectedly,
the gate returns a stop decision (budget_breaker_open / source="disabled")
rather than propagating. The caller is responsible for returning the
appropriate `TextSuggestionResponse` / `VisionSuggestionResponse`.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Protocol as TypingProtocol

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.services.usage_store import DBUsageStore, UsageStore

# Lazy import for RedisUsageStore so the module can be imported without redis
# installed (pytest without dev extras will use DBUsageStore, which is the default).
_RedisUsageStoreClass = None  # type: ignore[assignment]


def _get_redis_store():
    global _RedisUsageStoreClass
    if _RedisUsageStoreClass is None:
        from app.services.redis_usage_store import (  # noqa: PLC0415
            RedisUsageStore,
        )

        _RedisUsageStoreClass = RedisUsageStore
    return _RedisUsageStoreClass()


def _resolve_store(store: UsageStore | None) -> UsageStore:
    """Return the correct UsageStore based on settings when no store is injected."""
    if store is not None:
        return store
    settings = get_settings()
    if settings.ai_store_backend == "redis":
        return _get_redis_store()
    return DBUsageStore()

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class GovernanceDecision:
    allowed: bool
    reason: str  # "ok" or one of the four stop reasons
    source: str  # "disabled" for budget_breaker_open, "fallback" for the rest

    @classmethod
    def ok(cls) -> "GovernanceDecision":
        return cls(allowed=True, reason="ok", source="ai")

    @classmethod
    def stop(cls, reason: str, source: str = "fallback") -> "GovernanceDecision":
        return cls(allowed=False, reason=reason, source=source)


def check_governance(
    *,
    user_id,
    ip_address: str,
    db: Session,
    store: UsageStore | None = None,
) -> GovernanceDecision:
    """Check all governance layers. Returns a stop decision or OK.

    Quota/budget increments happen INSIDE this call, atomically with the
    check, so the counter reflects accepted attempts, not post-call outcomes.

    FAIL-CLOSED: any unexpected exception from the store or DB is caught here
    and converted to a deterministic stop decision. No exception text is
    forwarded to callers or included in log messages.
    """
    settings = get_settings()
    if not settings.ai_quota_enabled:
        return GovernanceDecision.ok()

    _store = _resolve_store(store)

    try:
        return _run_governance_checks(
            user_id=user_id,
            ip_address=ip_address,
            db=db,
            store=_store,
            settings=settings,
        )
    except Exception:  # noqa: BLE001
        # Store or DB raised unexpectedly. Log safe metadata only — no
        # exception message, no user data, no DB detail.
        logger.error(
            "AI governance: store error — failing closed (budget_breaker_open).",
        )
        return GovernanceDecision.stop("budget_breaker_open", source="disabled")


def _run_governance_checks(
    *,
    user_id,
    ip_address: str,
    db: Session,
    store: UsageStore,
    settings,
) -> GovernanceDecision:
    """Inner check logic — all store calls live here so the outer wrapper
    can catch any exception as a single boundary.
    """
    # Layer 1: Per-IP rate limit (cheapest, blocks bots)
    if not store.check_and_increment_ip_rate(ip_address=ip_address, db=db):
        logger.warning(
            "AI governance: IP rate limited.",
            extra={"ip_address": ip_address},
        )
        return GovernanceDecision.stop("ip_rate_limited")

    # Layer 2: Access-code gate
    if not store.user_has_active_redemption(user_id=user_id, db=db):
        logger.warning(
            "AI governance: access code required.",
            extra={"user_id": str(user_id)},
        )
        return GovernanceDecision.stop("access_code_required")

    # Layer 3: Global budget circuit-breaker (before per-user, org-wide)
    global_count = store.check_and_increment_global_budget(db=db)
    if global_count > settings.ai_budget_daily_ceiling:
        logger.warning(
            "AI governance: budget breaker open.",
            extra={"global_count": global_count, "ceiling": settings.ai_budget_daily_ceiling},
        )
        return GovernanceDecision.stop("budget_breaker_open", source="disabled")

    # Layer 4: Per-user daily quota.
    # Use the access-code's own daily_call_quota when available; fall back
    # to the global AI_QUOTA_PER_USER_DAILY setting so behaviour is
    # unchanged for stores that do not implement get_user_quota_limit().
    code_quota: int | None = None
    if hasattr(store, "get_user_quota_limit"):
        code_quota = store.get_user_quota_limit(user_id=user_id, db=db)
    effective_quota = code_quota if code_quota is not None else settings.ai_quota_per_user_daily

    user_count = store.check_and_increment_user_quota(user_id=user_id, db=db)
    if user_count > effective_quota:
        logger.warning(
            "AI governance: user quota exceeded.",
            extra={"user_id": str(user_id), "user_count": user_count, "limit": effective_quota},
        )
        return GovernanceDecision.stop("quota_exceeded")

    return GovernanceDecision.ok()
