"""Store seam for per-user quota, global budget, and per-IP rate limiting.

A single `Protocol` so M3.5 can swap in Redis without touching governance logic.
The DB-backed implementation is the interim default.
"""

from __future__ import annotations

import hashlib
import logging
from datetime import UTC, datetime, timedelta
from typing import Protocol
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.access_code import AccessCode, AccessCodeRedemption
from app.models.usage_record import GlobalUsage, IPRateLog, UsageRecord

logger = logging.getLogger(__name__)


class UsageStore(Protocol):
    """Durable store for AI cost-governance counters and access-code state.

    All methods are synchronous by design (the gateway caller already runs in
    an async handler that offloads to a thread if needed). A Redis-backed
    implementation in M3.5 would implement this same Protocol.
    """

    def user_has_active_redemption(self, *, user_id: UUID, db: Session) -> bool: ...

    def redeem_code(self, *, user_id: UUID, plaintext: str, db: Session) -> bool: ...

    def get_user_quota_limit(self, *, user_id: UUID, db: Session) -> int | None: ...

    def check_and_increment_user_quota(
        self, *, user_id: UUID, db: Session
    ) -> int: ...

    def check_and_increment_global_budget(
        self, *, db: Session
    ) -> int: ...

    def check_and_increment_ip_rate(
        self, *, ip_address: str, db: Session
    ) -> bool: ...


class DBUsageStore:
    """DB-backed UsageStore using the usage_records / global_usage / ip_rate_log
    tables. Safe defaults: every check fails closed if the DB is unreachable."""

    def user_has_active_redemption(self, *, user_id: UUID, db: Session) -> bool:
        now = datetime.now(UTC)
        row = (
            db.query(AccessCodeRedemption)
            .join(AccessCode)
            .filter(
                AccessCodeRedemption.user_id == user_id,
                AccessCode.active == True,
            )
            .filter(
                (AccessCode.expires_at == None) | (AccessCode.expires_at > now)
            )
            .first()
        )
        return row is not None

    def get_user_quota_limit(self, *, user_id: UUID, db: Session) -> int | None:
        """Return the highest daily_call_quota from all active redemptions for the user.

        Returns None if the user has no active redemption (caller should fall back
        to the global AI_QUOTA_PER_USER_DAILY setting).
        """
        now = datetime.now(UTC)
        rows = (
            db.query(AccessCode.daily_call_quota)
            .join(AccessCodeRedemption, AccessCodeRedemption.access_code_id == AccessCode.id)
            .filter(
                AccessCodeRedemption.user_id == user_id,
                AccessCode.active == True,
            )
            .filter(
                (AccessCode.expires_at == None) | (AccessCode.expires_at > now)
            )
            .all()
        )
        if not rows:
            return None
        # Prefer the highest active quota if the user has redeemed multiple codes.
        return max(r[0] for r in rows)


    def redeem_code(self, *, user_id: UUID, plaintext: str, db: Session) -> bool:
        code_hash = hashlib.sha256(plaintext.encode()).hexdigest()
        now = datetime.now(UTC)

        access_code = (
            db.query(AccessCode)
            .filter(AccessCode.code_hash == code_hash, AccessCode.active == True)
            .filter(
                (AccessCode.expires_at == None) | (AccessCode.expires_at > now)
            )
            .with_for_update()
            .first()
        )
        if access_code is None:
            return False

        if access_code.max_redemptions is not None and access_code.times_redeemed >= access_code.max_redemptions:
            return False

        # One redemption per user per code
        existing = (
            db.query(AccessCodeRedemption)
            .filter(
                AccessCodeRedemption.user_id == user_id,
                AccessCodeRedemption.access_code_id == access_code.id,
            )
            .first()
        )
        if existing is not None:
            return False

        access_code.times_redeemed += 1
        redemption = AccessCodeRedemption(user_id=user_id, access_code_id=access_code.id)
        db.add(redemption)
        db.commit()
        return True

    def check_and_increment_user_quota(
        self, *, user_id: UUID, db: Session
    ) -> int:
        """Increment the per-user daily counter. Returns the new count.
        Caller compares against ai_quota_per_user_daily.
        """
        settings = get_settings()
        today = _utc_date_str()
        row = (
            db.query(UsageRecord)
            .filter(UsageRecord.user_id == user_id, UsageRecord.date == today)
            .with_for_update()
            .first()
        )
        if row is None:
            row = UsageRecord(user_id=user_id, date=today, call_count=1)
            db.add(row)
        else:
            row.call_count += 1
        db.commit()
        return row.call_count

    def check_and_increment_global_budget(
        self, *, db: Session
    ) -> int:
        """Increment the global daily counter. Returns the new count.
        Caller compares against ai_budget_daily_ceiling.
        """
        settings = get_settings()
        today = _utc_date_str()
        cost = settings.ai_estimated_cost_per_call
        row = (
            db.query(GlobalUsage)
            .filter(GlobalUsage.date == today)
            .with_for_update()
            .first()
        )
        if row is None:
            row = GlobalUsage(date=today, call_count=1, estimated_cost=cost)
            db.add(row)
        else:
            row.call_count += 1
            row.estimated_cost += cost
        db.commit()
        logger.info(
            "Global AI budget counter updated.",
            extra={"date": today, "call_count": row.call_count, "estimated_cost": row.estimated_cost},
        )
        return row.call_count

    def check_and_increment_ip_rate(
        self, *, ip_address: str, db: Session
    ) -> bool:
        """Check and bump per-IP rate. Returns True if under limit, False if exceeded."""
        settings = get_settings()
        limit_str = settings.ai_ip_rate_limit  # e.g. "30/minute"
        max_count, window_seconds = _parse_rate_limit(limit_str)
        window_start = _ip_window_start(window_seconds)

        row = (
            db.query(IPRateLog)
            .filter(IPRateLog.ip_address == ip_address, IPRateLog.window_start == window_start)
            .with_for_update()
            .first()
        )
        if row is None:
            row = IPRateLog(ip_address=ip_address, window_start=window_start, count=1)
            db.add(row)
            db.commit()
            return True
        if row.count >= max_count:
            db.commit()
            return False
        row.count += 1
        db.commit()
        return True


def _utc_date_str() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%d")


def _ip_window_start(window_seconds: int) -> str:
    now = datetime.now(UTC)
    bucket = now.replace(second=0, microsecond=0)
    # Round down to nearest window
    epoch = int(bucket.timestamp())
    bucket_epoch = (epoch // window_seconds) * window_seconds
    return datetime.fromtimestamp(bucket_epoch, UTC).strftime("%Y-%m-%dT%H:%M:%S")


def _parse_rate_limit(limit_str: str) -> tuple[int, int]:
    """Parse "30/minute" -> (30, 60), "100/hour" -> (100, 3600)."""
    parts = limit_str.strip().split("/")
    max_count = int(parts[0])
    unit = parts[1].lower()
    if unit in ("minute", "minutes"):
        return max_count, 60
    if unit in ("hour", "hours"):
        return max_count, 3600
    raise ValueError(f"Unsupported rate-limit unit: {unit!r}")
