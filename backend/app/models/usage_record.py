from __future__ import annotations

from uuid import UUID

from sqlalchemy import Date, Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base_class import Base


class UsageRecord(Base):
    """Per-user, per-UTC-day AI call counter. Keyed on (user_id, date).

    The date column is a plain SQL DATE (no time zone); it stores the UTC date
    derived at call time so yesterday's counts never bind today.
    """

    __tablename__ = "usage_records"

    user_id: Mapped[UUID] = mapped_column(primary_key=True)
    date: Mapped[str] = mapped_column(String(10), primary_key=True)
    call_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class GlobalUsage(Base):
    """Org-wide per-UTC-day counter + estimated cost for budget circuit-breaker."""

    __tablename__ = "global_usage"

    date: Mapped[str] = mapped_column(String(10), primary_key=True)
    call_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    estimated_cost: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)


class IPRateLog(Base):
    """Per-IP rate-log window for distinct-from-quota IP rate limiting."""

    __tablename__ = "ip_rate_log"

    ip_address: Mapped[str] = mapped_column(String(45), primary_key=True)
    window_start: Mapped[str] = mapped_column(String(19), primary_key=True)
    count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
