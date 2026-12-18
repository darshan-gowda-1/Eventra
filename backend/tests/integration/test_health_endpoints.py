import pytest
from app.api.health import get_db_health_checker
from fastapi.testclient import TestClient


@pytest.mark.integration
def test_health_endpoint_returns_ok(client: TestClient) -> None:
    """GET /api/health must return 200 OK with service liveness metadata."""
    response = client.get("/api/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "EVENTRA"
    assert "timestamp" in body
    assert response.headers.get("X-Request-ID")


@pytest.mark.integration
def test_ready_endpoint_returns_200_when_database_reachable(client: TestClient) -> None:
    """GET /api/ready must return 200 OK when the database check succeeds."""
    client.app.dependency_overrides[get_db_health_checker] = lambda: lambda: True
    try:
        response = client.get("/api/ready")
    finally:
        client.app.dependency_overrides.clear()

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert body["database"] == "connected"
    assert "timestamp" in body


@pytest.mark.integration
def test_ready_endpoint_returns_503_when_database_unreachable(client: TestClient) -> None:
    """GET /api/ready must return 503 Service Unavailable when DB connectivity fails."""
    client.app.dependency_overrides[get_db_health_checker] = lambda: lambda: False
    try:
        response = client.get("/api/ready")
    finally:
        client.app.dependency_overrides.clear()

    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "unavailable"
    assert body["database"] == "disconnected"
    assert "timestamp" in body
