from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_health_reports_service():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["data"]["status"] == "ok"


def test_catalog_is_empty_until_configured():
    response = client.get("/api/public/catalog")
    assert response.status_code == 200
    assert response.json()["data"] == []
    assert response.json()["meta"]["configured"] is False


def test_session_fails_closed():
    response = client.get("/api/auth/session")
    assert response.status_code == 200
    assert response.json()["data"]["authenticated"] is False


def test_auth_endpoint_not_fake_success():
    response = client.post("/api/auth/login", json={"email": "test@example.com", "password": "not-real"})
    assert response.status_code == 501
    assert response.json()["error"]["code"] == "AUTH_NOT_IMPLEMENTED"


def test_unknown_member_api_not_fake_success():
    response = client.get("/api/member/wallet")
    assert response.status_code == 501
