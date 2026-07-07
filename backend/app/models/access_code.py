from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base_class import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class AccessCode(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "access_codes"

    code_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    label: Mapped[str] = mapped_column(String(255), nullable=False)
    daily_call_quota: Mapped[int] = mapped_column(Integer, nullable=False, default=20)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    max_redemptions: Mapped[int | None] = mapped_column(Integer, nullable=True)
    times_redeemed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    redemptions = relationship("AccessCodeRedemption", back_populates="access_code")


class AccessCodeRedemption(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "access_code_redemptions"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    access_code_id: Mapped[UUID] = mapped_column(
        ForeignKey("access_codes.id", ondelete="CASCADE"), nullable=False
    )

    user = relationship("User", back_populates="access_code_redemptions")
    access_code = relationship("AccessCode", back_populates="redemptions")
