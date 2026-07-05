from __future__ import annotations

from datetime import datetime
from uuid import UUID as UUIDValue

from sqlalchemy import DateTime, Enum, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from pgvector.sqlalchemy import Vector

from app.db.base_class import Base
from app.models.enums import ImageScope, PostCategory, PostStatus, PostType, enum_values
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class Post(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "posts"

    owner_user_id: Mapped[UUIDValue] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    post_type: Mapped[PostType] = mapped_column(
        Enum(
            PostType,
            name="post_type_enum",
            native_enum=False,
            create_constraint=True,
            values_callable=enum_values,
        ),
        nullable=False,
    )
    category: Mapped[PostCategory] = mapped_column(
        Enum(
            PostCategory,
            name="post_category_enum",
            native_enum=False,
            create_constraint=True,
            values_callable=enum_values,
        ),
        nullable=False,
    )
    title_public: Mapped[str] = mapped_column(String(255), nullable=False)
    description_public: Mapped[str | None] = mapped_column(Text(), nullable=True)
    description_private: Mapped[str | None] = mapped_column(Text(), nullable=True)
    raw_form_json_private: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    location_text: Mapped[str | None] = mapped_column(String(255), nullable=True)
    location_normalized: Mapped[str | None] = mapped_column(String(255), nullable=True)
    event_time_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    event_time_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[PostStatus] = mapped_column(
        Enum(
            PostStatus,
            name="post_status_enum",
            native_enum=False,
            create_constraint=True,
            values_callable=enum_values,
        ),
        nullable=False,
        default=PostStatus.DRAFT,
        index=True,
    )
    embedding: Mapped[list[float] | None] = mapped_column(Vector(384), nullable=True)

    owner = relationship("User", back_populates="posts")
    reports = relationship("Report", back_populates="post")

    @property
    def location_public(self) -> str | None:
        from app.services.sanitizer import sanitize_text
        return sanitize_text(self.location_text) if self.location_text else None

    @staticmethod
    def compute_location_search(location_text: str | None) -> str | None:
        """Lowercased location used for PUBLIC feed search.

        We deliberately do NOT run the full sanitizer here: the name-masking rule
        over-masks legitimate Title-Case place names ("Library Main Floor" would
        become "l**** m**** f****") and break ordinary location search. The PII
        oracle the audit found was confirming *structured* PII digits (phone,
        student/citizen ID, license, email); that is closed at query time by
        rejecting any query for which ``contains_raw_pii`` is true (see
        ``get_public_posts``), so structured PII can never be probed here.
        """
        return location_text.lower() if location_text else None

    @property
    def public_image_ids(self) -> list[UUIDValue]:
        images = getattr(self, "images", None) or []
        return [
            image.id
            for image in images
            if image.deleted_at is None
            and (
                image.scope == ImageScope.PUBLIC
                or getattr(image.scope, "value", image.scope) == ImageScope.PUBLIC.value
            )
        ]
