from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_endpoint() -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "campus-lost-found-api",
    }


def test_versioned_health_endpoint() -> None:
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_standard_error_shape_for_not_found() -> None:
    response = client.get("/missing-route")

    assert response.status_code == 404
    assert response.json() == {
        "error_code": "http_404",
        "message_key": "errors.http_404",
    }
