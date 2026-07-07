"""Cost-governance gate invoked before every AI provider call.

Checks (in order, cheapest first):
  1. Per-IP rate limit
  2. Access-code gate
  3. Per-user daily quota
  4. Global budget circuit-breaker

Fails CLOSED: every stop returns the deterministic fallback reason code,
never 500, never blocks publish. The caller is responsible for returning
the appropriate `TextSuggestionResponse` / `VisionSuggestionResponse`.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Protocol as TypingProtocol

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.services.usage_store import DBUsageStore, UsageStore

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
    """
    settings = get_settings()
    if not settings.ai_quota_enabled:
        return GovernanceDecision.ok()

    _store = store or DBUsageStore()

    # Layer 5: Per-IP rate limit (cheapest, blocks bots)
    if not _store.check_and_increment_ip_rate(ip_address=ip_address, db=db):
        logger.warning(
            "AI governance: IP rate limited.",
            extra={"ip_address": ip_address},
        )
        return GovernanceDecision.stop("ip_rate_limited")

    # Layer 2: Access-code gate
    if not _store.user_has_active_redemption(user_id=user_id, db=db):
        logger.warning(
            "AI governance: access code required.",
            extra={"user_id": str(user_id)},
        )
        return GovernanceDecision.stop("access_code_required")

    # Layer 4: Global budget circuit-breaker (before per-user, org-wide)
    global_count = _store.check_and_increment_global_budget(db=db)
    if global_count > settings.ai_budget_daily_ceiling:
        logger.warning(
            "AI governance: budget breaker open.",
            extra={"global_count": global_count, "ceiling": settings.ai_budget_daily_ceiling},
        )
        return GovernanceDecision.stop("budget_breaker_open", source="disabled")

    # Layer 3: Per-user daily quota
    user_count = _store.check_and_increment_user_quota(user_id=user_id, db=db)
    if user_count > settings.ai_quota_per_user_daily:
        logger.warning(
            "AI governance: user quota exceeded.",
            extra={"user_id": str(user_id), "user_count": user_count, "limit": settings.ai_quota_per_user_daily},
        )
        return GovernanceDecision.stop("quota_exceeded")

    return GovernanceDecision.ok()
