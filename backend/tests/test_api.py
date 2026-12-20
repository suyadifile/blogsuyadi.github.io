import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.main import app
from app.database import get_db
from app.models import Base

@pytest.fixture()
def client(monkeypatch):
    engine=create_engine("sqlite://",connect_args={"check_same_thread":False},poolclass=StaticPool)
    Base.metadata.create_all(engine)
    TestingSession=sessionmaker(bind=engine,autoflush=False,autocommit=False)
    def override_db():
        db=TestingSession()
        try: yield db
        finally: db.close()
    app.dependency_overrides[get_db]=override_db
    monkeypatch.delenv("ADMIN_EMAIL",raising=False)
    monkeypatch.delenv("ADMIN_PASSWORD_HASH",raising=False)
    monkeypatch.delenv("SMTP_HOST",raising=False)
    monkeypatch.delenv("SMTP_FROM",raising=False)
    with TestClient(app) as test_client: yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)
    engine.dispose()

def test_health_reports_service(client):
    response=client.get("/health")
    assert response.status_code==200
    assert response.json()["data"]["status"]=="ok"

def test_catalog_is_empty_until_configured(client):
    response=client.get("/api/public/catalog")
    assert response.status_code==200
    assert response.json()["data"]==[]
    assert response.json()["meta"]["configured"] is False

def test_member_session_fails_closed(client):
    response=client.get("/api/auth/session")
    assert response.status_code==200
    assert response.json()["data"]["authenticated"] is False
    assert response.json()["data"]["csrf_token"]

def test_login_rejects_unknown_account(client):
    response=client.post("/api/auth/login",json={"email":"missing@example.com","password":"long-not-real-password"})
    assert response.status_code==401
    assert response.json()["error"]["code"]=="LOGIN_FAILED"

def test_registration_requires_configured_email_delivery(client):
    response=client.post("/api/auth/register",json={"display_name":"Test User","email":"test@example.com","password":"a-very-long-test-password"})
    assert response.status_code==503
    assert response.json()["detail"]["code"]=="EMAIL_NOT_CONFIGURED"

def test_admin_login_is_standard_password_and_fails_closed_if_unconfigured(client):
    response=client.post("/api/admin/auth/login",json={"email":"admin@example.com","password":"not-real"})
    assert response.status_code==503
    assert response.json()["detail"]["code"]=="ADMIN_NOT_CONFIGURED"

def test_logout_requires_csrf(client):
    response=client.post("/api/auth/logout")
    assert response.status_code==403
    assert response.json()["detail"]["code"]=="CSRF_FAILED"

def test_unknown_member_api_not_fake_success(client):
    response=client.get("/api/member/wallet")
    assert response.status_code==501

def test_login_attempts_are_throttled(client):
    payload={"email":"throttle@example.com","password":"not-a-real-password"}
    for _ in range(10):
        response=client.post("/api/auth/login",json=payload)
        assert response.status_code==401
    response=client.post("/api/auth/login",json=payload)
    assert response.status_code==429
    assert response.json()["detail"]["code"]=="LOGIN_RATE_LIMIT"

def test_member_profile_requires_authenticated_session(client):
    response=client.get("/api/member/profile")
    assert response.status_code==401
    assert response.json()["error"]["code"]=="AUTH_REQUIRED"

def test_admin_dashboard_requires_admin_session(client):
    response=client.get("/api/admin/dashboard")
    assert response.status_code==401
    assert response.json()["error"]["code"]=="ADMIN_AUTH_REQUIRED"

def test_admin_member_list_requires_admin_session(client):
    response=client.get("/api/admin/members")
    assert response.status_code==401
    assert response.json()["error"]["code"]=="ADMIN_AUTH_REQUIRED"
