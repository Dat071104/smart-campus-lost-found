"""Redis-backed UsageStore for shared mutable counters / rate windows / budget.

Access-code source of truth remains in the database (DBUsageStore delegates).
Only high-turnover counters (per-user daily quota, global budget, per-IP rate)
are moved to Redis with TTL-based expiry.

Fail-closed: if Redis is unreachable all governance checks return False/stop.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Protocol as TypingProtocol
from uuid import UUID

import redis as redis_lib
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.services.usage_store import (
    DBUsageStore,
    _ip_window_start,
    _parse_rate_limit,
    _utc_date_str,
)

logger = logging.getLogger(__name__)

# TTL margin (seconds) beyond a full UTC day so the counter does not expire
# before midnight resets naturally. 25 hours covers the longest possible day
# (DST transitions are irrelevant for UTC, but 25h is a safe round number).
_TTL_DAY_MARGIN = 25 * 3600  # 25 hours


def _get_redis_client() -> redis_lib.Redis | None:
    """Return a Redis client or None if connection fails."""
    settings = get_settings()
    try:
        client = redis_lib.Redis.from_url(
            settings.redis_url,
            socket_timeout=settings.redis_socket_timeout,
            decode_responses=True,
        )
        # Ping to verify the connection is live
        client.ping()
        return client
    except Exception:
        logger.error(
            "Redis usage store: connection failed — falling back to fail-closed.",
        )
        return None


def get_global_budget_snapshot() -> tuple[int, float] | None:
    """Read today's global budget counter from Redis for observability."""
    client = _get_redis_client()
    if client is None:
        return None

    settings = get_settings()
    key = f"usage:global:{_utc_date_str()}"
    try:
        raw_count = client.get(key)
        call_count = int(raw_count) if raw_count is not None else 0
        estimated_cost = round(call_count * settings.ai_estimated_cost_per_call, 6)
        return call_count, estimated_cost
    except Exception:
        logger.error(
            "Redis usage store: global budget GET failed - no snapshot available.",
        )
        return None
    finally:
        client.close()


class RedisUsageStore:
    """UsageStore with Redis for mutable counters, DB for access-code state.

    Methods that touch access codes delegate to DBUsageStore (the database
    remains the authoritative source for access-code data). Quota/budget/rate
    counters are stored in Redis with TTL-based auto-expiry.
    """

    def __init__(self) -> None:
        self._db_store = DBUsageStore()

    # ── access-code delegates (DB is source of truth) ──────────────────────────

    def user_has_active_redemption(self, *, user_id: UUID, db: Session) -> bool:
        return self._db_store.user_has_active_redemption(user_id=user_id, db=db)

    def redeem_code(self, *, user_id: UUID, plaintext: str, db: Session) -> bool:
        return self._db_store.redeem_code(user_id=user_id, plaintext=plaintext, db=db)

    def get_user_quota_limit(self, *, user_id: UUID, db: Session) -> int | None:
        return self._db_store.get_user_quota_limit(user_id=user_id, db=db)

    # ── Redis-backed counters ──────────────────────────────────────────────────

    def check_and_increment_user_quota(
        self, *, user_id: UUID, db: Session
    ) -> int:
        """Increment per-user daily counter in Redis. Returns new count."""
        client = _get_redis_client()
        if client is None:
            return 999_999_999  # fail-closed: exceeds any reasonable quota

        today = _utc_date_str()
        key = f"usage:user:{user_id}:{today}"
        try:
            count = client.incr(key)
            if count == 1:
                client.expire(key, _TTL_DAY_MARGIN)
            return count
        except Exception:
            logger.error(
                "Redis usage store: user quota INCR failed — returning overflow.",
            )
            return 999_999_999

    def check_and_increment_global_budget(
        self, *, db: Session
    ) -> int:
        """Increment global daily counter in Redis. Returns new count."""
        client = _get_redis_client()
        if client is None:
            return 999_999_999  # fail-closed: trips the breaker

        today = _utc_date_str()
        key = f"usage:global:{today}"
        try:
            count = client.incr(key)
            if count == 1:
                client.expire(key, _TTL_DAY_MARGIN)
            logger.info(
                "Global AI budget counter updated (Redis).",
                extra={"date": today, "call_count": count},
            )
            return count
        except Exception:
            logger.error(
                "Redis usage store: global budget INCR failed — returning overflow.",
            )
            return 999_999_999

    def check_and_increment_ip_rate(
        self, *, ip_address: str, db: Session
    ) -> bool:
        """Check and bump per-IP rate in Redis. Returns True if under limit."""
        client = _get_redis_client()
        if client is None:
            return False  # fail-closed: deny when Redis is unreachable

        settings = get_settings()
        limit_str = settings.ai_ip_rate_limit  # e.g. "30/minute"
        max_count, window_seconds = _parse_rate_limit(limit_str)
        window_start = _ip_window_start(window_seconds)
        key = f"rate:ip:{ip_address}:{window_start}"

        try:
            count = client.incr(key)
            if count == 1:
                # TTL = one window + small margin so the key cleans itself up
                client.expire(key, window_seconds + 60)
            return count <= max_count
        except Exception:
            logger.error(
                "Redis usage store: IP rate INCR failed — denying request.",
            )
            return False
