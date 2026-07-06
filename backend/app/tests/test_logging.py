import io
import logging

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.logging import APP_LOGGER_NAME, build_log_formatter


def test_login_request_logging_never_emits_password_or_request_body(client: TestClient, monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "log_requests_enabled", True)
    monkeypatch.setattr(settings, "log_format", "plain")

    logger = logging.getLogger(APP_LOGGER_NAME)
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(build_log_formatter(settings))
    logger.addHandler(handler)

    try:
        client.post(
            "/api/v1/auth/register",
            json={
                "email": "privacy-log@example.edu",
                "password": "Password123!",
                "locale": "vi",
            },
        )
        stream.truncate(0)
        stream.seek(0)

        client.post(
            "/api/v1/auth/login",
            json={
                "email": "privacy-log@example.edu",
                "password": "Password123!",
            },
        )

        log_output = stream.getvalue()
    finally:
        logger.removeHandler(handler)

    assert "Password123!" not in log_output
    assert "\"password\"" not in log_output
    assert "\"email\"" not in log_output
    assert "method=POST" in log_output
    assert "path=/api/v1/auth/login" in log_output
    assert "status_code=200" in log_output
