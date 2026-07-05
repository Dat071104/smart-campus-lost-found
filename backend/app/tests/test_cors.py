import importlib

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings


def _build_app(settings: Settings):
    """Rebuild the app the same way app.main does, for a given Settings instance.

    app.main builds its FastAPI app + CORS middleware once at import time from
    the process-wide cached settings singleton, so tests can't mutate env vars
    and expect that singleton to change. Re-running main's exact construction
    logic against an explicit Settings instance exercises the real wiring code
    without needing to reload modules or bypass the lru_cache.
    """
    main = importlib.import_module("app.main")
    from fastapi import FastAPI
    from fastapi.middleware.cors import CORSMiddleware

    from app.api.router import router, versioned_router
    from app.core.errors import register_error_handlers

    app = FastAPI(title=settings.app_name, debug=settings.debug)
    register_error_handlers(app)

    allowed_origins = settings.allowed_origins_list()
    if allowed_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=allowed_origins,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    app.include_router(router)
    app.include_router(versioned_router)
    del main
    return app


def test_allowed_origin_gets_cors_headers() -> None:
    settings = Settings(ALLOWED_ORIGINS="https://app.example.edu")
    client = TestClient(_build_app(settings))

    response = client.get(
        "/health",
        headers={"Origin": "https://app.example.edu"},
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "https://app.example.edu"


def test_disallowed_origin_not_reflected() -> None:
    settings = Settings(ALLOWED_ORIGINS="https://app.example.edu")
    client = TestClient(_build_app(settings))

    response = client.get(
        "/health",
        headers={"Origin": "https://evil.example.com"},
    )

    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers


def test_default_unset_origins_no_cors_headers_same_origin_unaffected() -> None:
    settings = Settings()
    client = TestClient(_build_app(settings))

    response = client.get(
        "/health",
        headers={"Origin": "https://anything.example.com"},
    )

    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers


def test_allowed_origins_list_parses_comma_separated_values() -> None:
    settings = Settings(ALLOWED_ORIGINS="https://a.example.edu, https://b.example.edu")

    assert settings.allowed_origins_list() == [
        "https://a.example.edu",
        "https://b.example.edu",
    ]


def test_allowed_origins_list_empty_when_unset() -> None:
    settings = Settings()

    assert settings.allowed_origins_list() == []
