from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.session import SessionLocal
from app.main import app
from app.models.enums import Locale, UserRole
from app.models.user import User


@pytest.fixture()
def client() -> Generator[TestClient, None, None]:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def db_session(clean_database: None) -> Generator[Session, None, None]:
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def auth_headers(client: TestClient) -> dict:
    """Register and login a user, return auth headers."""
    client.post(
        "/api/v1/auth/register",
        json={
            "email": "user1@example.edu",
            "password": "Password123!",
            "locale": "vi",
        },
    )
    login_response = client.post(
        "/api/v1/auth/login",
        json={
            "email": "user1@example.edu",
            "password": "Password123!",
        },
    )
    assert login_response.status_code == 200
    token = login_response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def get_or_create_second_user_headers(client: TestClient):
    """Factory fixture: returns a callable that returns second user's auth headers."""
    _cached: dict | None = None

    def _inner() -> dict:
        nonlocal _cached
        if _cached is not None:
            return _cached
        client.post(
            "/api/v1/auth/register",
            json={
                "email": "user2@example.edu",
                "password": "Password123!",
                "locale": "en",
            },
        )
        login_response = client.post(
            "/api/v1/auth/login",
            json={
                "email": "user2@example.edu",
                "password": "Password123!",
            },
        )
        assert login_response.status_code == 200
        token = login_response.json()["access_token"]
        _cached = {"Authorization": f"Bearer {token}"}
        return _cached

    return _inner


@pytest.fixture()
def get_or_create_third_user_headers(client: TestClient):
    """Factory fixture: returns a callable that returns third user's auth headers."""
    _cached: dict | None = None

    def _inner() -> dict:
        nonlocal _cached
        if _cached is not None:
            return _cached
        client.post(
            "/api/v1/auth/register",
            json={
                "email": "user3@example.edu",
                "password": "Password123!",
                "locale": "vi",
            },
        )
        login_response = client.post(
            "/api/v1/auth/login",
            json={
                "email": "user3@example.edu",
                "password": "Password123!",
            },
        )
        assert login_response.status_code == 200
        token = login_response.json()["access_token"]
        _cached = {"Authorization": f"Bearer {token}"}
        return _cached

    return _inner


@pytest.fixture(autouse=True)
def clean_database() -> Generator[None, None, None]:
    with SessionLocal() as session:
        session.execute(text("TRUNCATE TABLE access_code_redemptions, audit_logs, reports, posts, background_jobs, matches, conversations, messages, notifications, post_images, access_codes, usage_records, global_usage, ip_rate_log, users RESTART IDENTITY CASCADE"))
        session.commit()

    yield

    with SessionLocal() as session:
        session.execute(text("TRUNCATE TABLE access_code_redemptions, audit_logs, reports, posts, background_jobs, matches, conversations, messages, notifications, post_images, access_codes, usage_records, global_usage, ip_rate_log, users RESTART IDENTITY CASCADE"))
        session.commit()


@pytest.fixture(autouse=True)
def disable_semantic_matching_by_default(monkeypatch) -> None:
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "enable_semantic_matching", False)

