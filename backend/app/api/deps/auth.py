from __future__ import annotations

from uuid import UUID

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.errors import ApiException
from app.core.security import decode_access_token
from app.db.session import get_db
from app.models.enums import UserRole
from app.models.user import User
from app.services.auth import get_user_by_id

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None:
        raise ApiException(
            status_code=401,
            error_code="authentication_required",
            message_key="auth.errors.authentication_required",
        )

    payload = decode_access_token(credentials.credentials)
    user_id = UUID(payload["sub"])
    user = get_user_by_id(db, user_id)

    if user is None:
        raise ApiException(
            status_code=401,
            error_code="invalid_token",
            message_key="auth.errors.invalid_token",
        )

    return user


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role is not UserRole.ADMIN:
        raise ApiException(
            status_code=403,
            error_code="forbidden",
            message_key="auth.errors.forbidden",
        )

    return current_user
