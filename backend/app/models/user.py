from __future__ import annotations

from sqlalchemy import Enum, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base_class import Base
from app.models.enums import Locale, UserRole, enum_values
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(320), unique=True, nullable=False)
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    role: Mapped[UserRole] = mapped_column(
        Enum(
            UserRole,
            name="user_role_enum",
            native_enum=False,
            create_constraint=True,
            values_callable=enum_values,
        ),
        nullable=False,
        default=UserRole.USER,
    )
    locale: Mapped[Locale] = mapped_column(
        Enum(
            Locale,
            name="locale_enum",
            native_enum=False,
            create_constraint=True,
            values_callable=enum_values,
        ),
        nullable=False,
        default=Locale.VI,
    )

    posts = relationship("Post", back_populates="owner")
    submitted_reports = relationship("Report", back_populates="reporter")
    audit_logs = relationship("AuditLog", back_populates="actor")
    access_code_redemptions = relationship("AccessCodeRedemption", back_populates="user")
