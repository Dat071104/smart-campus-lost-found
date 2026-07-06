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
    assert response.json() == {
        "status": "ok",
        "service": "campus-lost-found-api",
        "database": "ok",
    }


def test_versioned_readiness_endpoint_returns_503_when_database_ping_fails(client: TestClient, monkeypatch) -> None:
    def _boom(_db) -> None:
        raise RuntimeError("db unavailable")

    monkeypatch.setattr("app.api.routes.health.probe_database_readiness", _boom)

    response = client.get("/api/v1/health/ready")

    assert response.status_code == 503
    assert response.json() == {
        "status": "degraded",
        "service": "campus-lost-found-api",
        "database": "unavailable",
    }


def test_standard_error_shape_for_not_found(client: TestClient) -> None:
    response = client.get("/missing-route")

    assert response.status_code == 404
    assert response.json() == {
        "error_code": "http_404",
        "message_key": "errors.http_404",
    }
