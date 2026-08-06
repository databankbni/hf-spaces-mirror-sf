from fastapi.testclient import TestClient

from main import create_app


def test_health_endpoint(settings) -> None:
    with TestClient(create_app(settings)) as client:
        response = client.get("/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["success"] is True
    assert payload["metadata"]["status"] == "healthy"
    assert response.headers["x-request-id"] == payload["request_id"]
