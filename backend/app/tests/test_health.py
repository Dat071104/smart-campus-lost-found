from fastapi.testclient import TestClient

def test_health_endpoint(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "campus-lost-found-api",
    }


def test_versioned_health_endpoint(client: TestClient) -> None:
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_readiness_endpoint_returns_200_when_database_is_reachable(client: TestClient) -> None:
    response = client.get("/health/ready")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "campus-lost-found-api"
    assert body["database"] == "ok"
    assert body["store_backend"] == "db"
    assert body["redis"] in ("ok", "not_configured")


def test_versioned_readiness_endpoint_returns_503_when_database_ping_fails(client: TestClient, monkeypatch) -> None:
    def _boom(_db) -> None:
        raise RuntimeError("db unavailable")

    monkeypatch.setattr("app.api.routes.health.probe_database_readiness", _boom)

    response = client.get("/api/v1/health/ready")

    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "degraded"
    assert body["service"] == "campus-lost-found-api"
    assert body["database"] == "unavailable"
    assert body["store_backend"] == "db"
    # Redis should be not_configured since the default backend is "db"
    assert body["redis"] == "not_configured"


def test_readiness_endpoint_returns_503_when_redis_is_configured_but_unavailable(
    client: TestClient,
    monkeypatch,
) -> None:
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "ai_store_backend", "redis")
    monkeypatch.setattr("app.api.routes.health._probe_redis", lambda: "unavailable")

    response = client.get("/api/v1/health/ready")

    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "degraded"
    assert body["service"] == "campus-lost-found-api"
    assert body["database"] == "ok"
    assert body["store_backend"] == "redis"
    assert body["redis"] == "unavailable"


def test_standard_error_shape_for_not_found(client: TestClient) -> None:
    response = client.get("/missing-route")

    assert response.status_code == 404
    assert response.json() == {
        "error_code": "http_404",
        "message_key": "errors.http_404",
    }
