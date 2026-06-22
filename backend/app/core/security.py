from __future__ import annotations

from datetime import UTC, datetime, timedelta
import hashlib
import hmac
from uuid import UUID

import jwt
from pwdlib import PasswordHash

from app.core.config import get_settings
from app.core.errors import ApiException
from app.models.enums import UserRole

password_hash = PasswordHash.recommended()


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(password: str, password_hash_value: str | None) -> bool:
    if not password_hash_value:
        return False
    return password_hash.verify(password, password_hash_value)


def create_access_token(*, user_id: UUID, role: UserRole) -> str:
    settings = get_settings()
    expires_at = datetime.now(UTC) + timedelta(minutes=settings.access_token_expire_minutes)
    payload = {
        "sub": str(user_id),
        "role": role.value,
        "exp": expires_at,
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict[str, str]:
    settings = get_settings()

    try:
        payload = jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
    except jwt.PyJWTError as exc:
        raise ApiException(
            status_code=401,
            error_code="invalid_token",
            message_key="auth.errors.invalid_token",
        ) from exc

    subject = payload.get("sub")
    if not isinstance(subject, str) or not subject:
        raise ApiException(
            status_code=401,
            error_code="invalid_token",
            message_key="auth.errors.invalid_token",
        )

    return payload


def hash_preview_state(*parts: str | None) -> str:
    payload = "\x1f".join("" if part is None else part for part in parts)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def create_preview_token(
    *,
    post_id: UUID,
    owner_user_id: UUID,
    updated_at: datetime,
    private_content_hash: str,
    public_content_hash: str,
) -> str:
    settings = get_settings()
    token_payload = "|".join(
        [
            str(post_id),
            str(owner_user_id),
            updated_at.isoformat(),
            private_content_hash,
            public_content_hash,
        ]
    )
    signature = hmac.new(
        settings.jwt_secret_key.encode("utf-8"),
        token_payload.encode("utf-8"),
        hashlib.sha256,
    )
    return signature.hexdigest()


def verify_preview_token(expected_token: str, provided_token: str) -> bool:
    return hmac.compare_digest(expected_token, provided_token)
