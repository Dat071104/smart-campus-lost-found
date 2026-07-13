from __future__ import annotations

from datetime import datetime
from uuid import UUID as UUIDValue

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Integer, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base_class import Base
from app.models.enums import ImageScope, enum_values
from app.models.mixins import UUIDPrimaryKeyMixin


class PostImage(UUIDPrimaryKeyMixin, Base):
    """Tracks uploaded images for posts and chat messages.

    storage_key is a server-generated UUID basename (e.g. uuid4.jpg).
    original_filename is stored for display only; never used as a path component.
    server_redaction_applied marks durable provenance that the stored bytes are a
    server-generated redacted derivative (student-card public path only).
    """

    __tablename__ = "post_images"

    owner_user_id: Mapped[UUIDValue] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    post_id: Mapped[UUIDValue | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("posts.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    conversation_id: Mapped[UUIDValue | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    message_id: Mapped[UUIDValue | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("messages.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    # Server-generated filename: uuid4 + safe extension. Never a user-supplied path.
    storage_key: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    # Original filename from client – stored for display only, never used as a path.
    original_filename: Mapped[str | None] = mapped_column(String(500), nullable=True)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    scope: Mapped[ImageScope] = mapped_column(
        Enum(
            ImageScope,
            name="image_scope_enum",
            native_enum=False,
            create_constraint=True,
            values_callable=enum_values,
        ),
        nullable=False,
        default=ImageScope.PRIVATE,
        index=True,
    )
    # Durable server-side provenance for redacted student-card derivatives.
    # Client-only redaction flags must never set this field.
    server_redaction_applied: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default="false",
        index=True,
    )
    redaction_rect_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        index=True,
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # Relationships
    owner = relationship("User", backref="images")
    post = relationship("Post", backref="images")
    conversation = relationship("Conversation", backref="images")
    message = relationship("Message", backref="images")
