from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiException
from app.core.security import create_access_token, hash_password, verify_password
from app.models.enums import Locale, UserRole
from app.models.user import User
from app.schemas.auth import AuthSessionResponse, UserProfile


def get_user_by_email(db: Session, email: str) -> User | None:
    statement = select(User).where(User.email == email.lower())
    return db.execute(statement).scalar_one_or_none()


def get_user_by_id(db: Session, user_id: UUID) -> User | None:
    statement = select(User).where(User.id == user_id)
    return db.execute(statement).scalar_one_or_none()


def create_user(db: Session, *, email: str, password: str, locale: Locale) -> User:
    normalized_email = email.lower()

    if get_user_by_email(db, normalized_email) is not None:
        raise ApiException(
            status_code=409,
            error_code="email_already_exists",
            message_key="auth.errors.email_already_exists",
        )

    user = User(
        email=normalized_email,
        password_hash=hash_password(password),
        role=UserRole.USER,
        locale=locale,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def authenticate_user(db: Session, *, email: str, password: str) -> User:
    user = get_user_by_email(db, email.lower())

    if user is None or not verify_password(password, user.password_hash):
        raise ApiException(
            status_code=401,
            error_code="invalid_credentials",
            message_key="auth.errors.invalid_credentials",
        )

    return user


def update_user_locale(db: Session, *, user: User, locale: Locale) -> User:
    user.locale = locale
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def build_auth_session(user: User) -> AuthSessionResponse:
    return AuthSessionResponse(
        access_token=create_access_token(user_id=user.id, role=user.role),
        user=UserProfile.model_validate(user),
    )
