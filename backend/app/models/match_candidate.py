from __future__ import annotations

from uuid import UUID as UUIDValue

from sqlalchemy import Float, String, ForeignKey, UniqueConstraint, CheckConstraint
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base_class import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class MatchCandidate(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "match_candidates"

    __table_args__ = (
        UniqueConstraint("source_post_id", "candidate_post_id", name="uq_source_candidate_pair"),
        CheckConstraint("source_post_id != candidate_post_id", name="chk_source_candidate_not_same"),
    )

    source_post_id: Mapped[UUIDValue] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("posts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    candidate_post_id: Mapped[UUIDValue] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("posts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    score: Mapped[float] = mapped_column(Float, nullable=False)
    score_level: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    score_breakdown_json: Mapped[dict] = mapped_column(JSONB, nullable=False)
    system_status: Mapped[str] = mapped_column(String(50), nullable=False, default="active", index=True)
    user_action: Mapped[str | None] = mapped_column(String(50), nullable=True)

    # Relationships
    source_post = relationship("Post", foreign_keys=[source_post_id], backref="candidates_as_source")
    candidate_post = relationship("Post", foreign_keys=[candidate_post_id], backref="candidates_as_candidate")
