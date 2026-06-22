from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models.enums import Locale, UserRole
from app.models.user import User


def register_user(client: TestClient, *, email: str = "student@example.edu", password: str = "Password123!") -> dict:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": password,
            "locale": "vi",
        },
    )

    assert response.status_code == 201
    return response.json()


def test_register_and_login_flow(client: TestClient) -> None:
    session_payload = register_user(client)

    assert session_payload["token_type"] == "bearer"
    assert session_payload["user"]["email"] == "student@example.edu"
    assert "password_hash" not in session_payload["user"]

    login_response = client.post(
        "/api/v1/auth/login",
        json={
            "email": "student@example.edu",
            "password": "Password123!",
        },
    )

    assert login_response.status_code == 200
    assert login_response.json()["user"]["role"] == "user"


def test_get_me_returns_current_user(client: TestClient) -> None:
    session_payload = register_user(client)
    token = session_payload["access_token"]

    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json()["email"] == "student@example.edu"
    assert "password_hash" not in response.json()


def test_patch_locale_persists_for_authenticated_user(client: TestClient) -> None:
    session_payload = register_user(client)
    token = session_payload["access_token"]

    patch_response = client.patch(
        "/api/v1/auth/me/locale",
        json={"locale": "en"},
        headers={"Authorization": f"Bearer {token}"},
    )

    assert patch_response.status_code == 200
    assert patch_response.json()["locale"] == "en"

    me_response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert me_response.status_code == 200
    assert me_response.json()["locale"] == "en"


def test_user_is_blocked_from_admin_route(client: TestClient) -> None:
    session_payload = register_user(client)
    token = session_payload["access_token"]

    response = client.get(
        "/api/v1/admin/health",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 403
    assert response.json() == {
        "error_code": "forbidden",
        "message_key": "auth.errors.forbidden",
    }


def test_admin_is_allowed_on_admin_route(client: TestClient, db_session: Session) -> None:
    admin_user = User(
        email="admin@example.edu",
        password_hash=hash_password("Password123!"),
        role=UserRole.ADMIN,
        locale=Locale.EN,
    )
    db_session.add(admin_user)
    db_session.commit()
    db_session.refresh(admin_user)

    login_response = client.post(
        "/api/v1/auth/login",
        json={
            "email": "admin@example.edu",
            "password": "Password123!",
        },
    )
    token = login_response.json()["access_token"]

    response = client.get(
        "/api/v1/admin/health",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "scope": "admin",
    }


def test_unauthenticated_request_uses_standard_error_shape(client: TestClient) -> None:
    response = client.get("/api/v1/auth/me")

    assert response.status_code == 401
    assert response.json() == {
        "error_code": "authentication_required",
        "message_key": "auth.errors.authentication_required",
    }


def test_invalid_credentials_do_not_reveal_email_existence(client: TestClient) -> None:
    register_user(client)

    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": "student@example.edu",
            "password": "WrongPassword123!",
        },
    )

    assert response.status_code == 401
    assert response.json() == {
        "error_code": "invalid_credentials",
        "message_key": "auth.errors.invalid_credentials",
    }
