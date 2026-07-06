from __future__ import annotations

import pytest

from app.core.config import get_settings
from app.core.rate_limit import limiter

VALID_DRAFT_PAYLOAD = {
    "post_type": "lost",
    "category": "wallet",
    "description": "Lost brown wallet near library",
    "private_identifying_info": "Brown leather wallet with initials ABC",
    "location_text": "Library main entrance",
    "event_time_start": "2026-06-22T08:00:00+07:00",
    "event_time_end": "2026-06-22T12:00:00+07:00",
}


@pytest.fixture(autouse=True)
def _reset_limiter_storage():
    # Shared in-memory counters persist across tests in the same process;
    # start and end each test with a clean slate so tests don't leak into
    # each other (or into the rest of the suite, where the limiter is exempt
    # by default but still accumulates hits).
    limiter.reset()
    yield
    limiter.reset()


def _register_and_login_payload(client, email: str) -> dict:
    client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "Password123!", "locale": "en"},
    )
    return {"email": email, "password": "Password123!"}


def test_login_not_throttled_when_rate_limiting_disabled_by_default(client) -> None:
    payload = _register_and_login_payload(client, "rl-disabled@example.edu")

    for _ in range(10):
        response = client.post("/api/v1/auth/login", json=payload)
        assert response.status_code == 200


def test_login_within_limit_succeeds_when_enabled(client, monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(settings, "rate_limit_login", "3/minute")

    payload = _register_and_login_payload(client, "rl-within-limit@example.edu")

    for _ in range(3):
        response = client.post("/api/v1/auth/login", json=payload)
        assert response.status_code == 200


def test_login_exceeding_limit_returns_429_when_enabled(client, monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(settings, "rate_limit_login", "2/minute")

    payload = _register_and_login_payload(client, "rl-exceeds-limit@example.edu")

    for _ in range(2):
        response = client.post("/api/v1/auth/login", json=payload)
        assert response.status_code == 200

    blocked = client.post("/api/v1/auth/login", json=payload)
    assert blocked.status_code == 429
    assert blocked.json()["error_code"] == "http_429"


def test_login_high_limit_does_not_throttle_when_enabled(client, monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(settings, "rate_limit_login", "1000/minute")

    payload = _register_and_login_payload(client, "rl-high-limit@example.edu")

    for _ in range(10):
        response = client.post("/api/v1/auth/login", json=payload)
        assert response.status_code == 200


def test_write_endpoint_rate_limited_when_enabled(client, auth_headers, monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(settings, "rate_limit_write", "2/minute")

    for _ in range(2):
        response = client.post("/api/v1/posts/drafts", json=VALID_DRAFT_PAYLOAD, headers=auth_headers)
        assert response.status_code == 201

    blocked = client.post("/api/v1/posts/drafts", json=VALID_DRAFT_PAYLOAD, headers=auth_headers)
    assert blocked.status_code == 429
    assert blocked.json()["error_code"] == "http_429"


def test_write_endpoint_not_throttled_when_rate_limiting_disabled_by_default(client, auth_headers) -> None:
    for _ in range(5):
        response = client.post("/api/v1/posts/drafts", json=VALID_DRAFT_PAYLOAD, headers=auth_headers)
        assert response.status_code == 201
