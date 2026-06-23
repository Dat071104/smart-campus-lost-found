from __future__ import annotations

from uuid import UUID as UUIDValue
from sqlalchemy import ForeignKey, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base_class import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class MatchConfirmation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "match_confirmations"

    __table_args__ = (
        UniqueConstraint(
            "match_id",
            "user_id",
            "confirmation_type",
            name="uq_match_user_confirmation_type",
        ),
    )

    match_id: Mapped[UUIDValue] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("matches.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[UUIDValue] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    confirmation_type: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        index=True,
    )
    metadata_json: Mapped[dict | None] = mapped_column(
        JSONB,
        nullable=True,
    )

    # Relationships
    match = relationship("Match", backref="confirmations")
    user = relationship("User", backref="confirmations")
