import os
os.environ.setdefault("DATABASE_URL", "sqlite:///./pytest-shared.db/./pytest-fallback.db")

from datetime import datetime, timezone
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from fastapi.testclient import TestClient

from app.database import get_db
from app.models import Base, Member, MemberSession, MemberToken
from app.main import app, password_hasher, settings
settings.api_allowed_origins = "http://testserver"
settings.session_cookie_secure = False
settings.smtp_host = "smtp.test"
settings.smtp_from_email = "noreply@example.test"
engine = create_engine("sqlite:///./pytest-shared.db", connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def override_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


client = TestClient(app)
from app import main as main_module
main_module.smtp_is_ready = lambda db: True
main_module.send_email = lambda db, recipient, subject, body: True


def clear_db():
    with TestingSessionLocal() as db:
        db.query(MemberSession).delete()
        db.query(Member).delete()
        db.commit()


def test_health_reports_service():
    assert client.get("/health").status_code == 200


def test_catalog_is_empty_until_configured():
    response = client.get("/api/public/catalog")
    assert response.status_code == 200
    assert response.json()["data"] == []
    assert response.json()["meta"]["configured"] is False


def test_register_normalizes_email_and_hashes_password():
    clear_db()
    response = client.post("/api/auth/register", json={
        "email": "  New.Member@Example.com ", "display_name": "New Member",
        "password": "LongSecurePassword_123"
    })
    assert response.status_code == 201
    data = response.json()["data"]
    assert data["email"] == "new.member@example.com"
    assert data["status"] == "pending_verification"
    with TestingSessionLocal() as db:
        member = db.scalar(select(Member).where(Member.email_normalized == "new.member@example.com"))
        assert member is not None
        assert member.password_hash.startswith("$argon2")
        assert member.password_hash != "LongSecurePassword_123"
        assert member.email_verified_at is None


def test_duplicate_registration_returns_409():
    clear_db()
    body = {"email": "duplicate@example.com", "display_name": "Duplicate", "password": "LongSecurePassword_123"}
    assert client.post("/api/auth/register", json=body).status_code == 201
    body["email"] = " DUPLICATE@example.com "
    assert client.post("/api/auth/register", json=body).status_code == 409


def test_register_rejects_short_password_and_bad_email():
    clear_db()
    assert client.post("/api/auth/register", json={"email":"valid@example.com","display_name":"Tester","password":"LongSecurePassword_123"}).status_code == 201
    assert client.post("/api/auth/register", json={"email":"x@example.com","display_name":"Tester","password":"short"}).status_code == 422
    assert client.post("/api/auth/register", json={"email":"not-an-email","display_name":"Tester","password":"LongSecurePassword_123"}).status_code == 422


def test_unverified_member_cannot_login():
    clear_db()
    client.post("/api/auth/register", json={"email":"pending@example.com","display_name":"Pending","password":"LongSecurePassword_123"})
    response = client.post("/api/auth/login", json={"email":"pending@example.com","password":"LongSecurePassword_123"})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "EMAIL_NOT_VERIFIED"


def test_active_member_login_session_and_logout():
    clear_db()
    client.cookies.clear()
    client.post("/api/auth/register", json={"email":"active@example.com","display_name":"Active","password":"LongSecurePassword_123"})
    with TestingSessionLocal() as db:
        member = db.scalar(select(Member).where(Member.email_normalized == "active@example.com"))
        member.status = "active"
        member.email_verified_at = datetime.now(timezone.utc)
        db.commit()
    login = client.post("/api/auth/login", json={"email":"active@example.com","password":"LongSecurePassword_123"})
    assert login.status_code == 200
    assert login.json()["data"]["authenticated"] is True
    assert client.cookies.get("pp_member_session")
    session = client.get("/api/auth/session")
    assert session.status_code == 200 and session.json()["data"]["authenticated"] is True
    with TestingSessionLocal() as db:
        record = db.scalar(select(MemberSession))
        assert record is not None
        assert len(record.token_hash) == 64
        assert record.token_hash != client.cookies.get("pp_member_session")
    logout = client.post("/api/auth/logout", headers={"Origin": "http://testserver"})
    assert logout.status_code == 200
    assert client.get("/api/auth/session").json()["data"]["authenticated"] is False


def test_wrong_password_does_not_authenticate():
    clear_db()
    client.cookies.clear()
    client.post("/api/auth/register", json={"email":"wrong@example.com","display_name":"Wrong","password":"LongSecurePassword_123"})
    with TestingSessionLocal() as db:
        member = db.scalar(select(Member).where(Member.email_normalized == "wrong@example.com"))
        member.status = "active"
        member.email_verified_at = datetime.now(timezone.utc)
        db.commit()
    response = client.post("/api/auth/login", json={"email":"wrong@example.com","password":"WrongPassword_123"})
    assert response.status_code == 401
    assert client.get("/api/auth/session").json()["data"]["authenticated"] is False


def test_profile_requires_authentication():
    clear_db()
    client.cookies.clear()
    assert client.get("/api/member/profile").status_code == 401


def test_profile_is_available_after_verified_login():
    clear_db()
    client.cookies.clear()
    client.post("/api/auth/register", json={"email":"profile@example.com","display_name":"Profile User","password":"LongSecurePassword_123"})
    with TestingSessionLocal() as db:
        member = db.scalar(select(Member).where(Member.email_normalized == "profile@example.com"))
        member.status = "active"
        member.email_verified_at = datetime.now(timezone.utc)
        db.commit()
    assert client.post("/api/auth/login", json={"email":"profile@example.com","password":"LongSecurePassword_123"}).status_code == 200
    response = client.get("/api/member/profile")
    assert response.status_code == 200
    assert response.json()["data"]["email"] == "profile@example.com"


def test_untrusted_browser_origin_is_rejected_for_mutations():
    response = client.post("/api/auth/register", headers={"Origin":"https://evil.example"}, json={"email":"origin@example.com","display_name":"Origin","password":"LongSecurePassword_123"})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "ORIGIN_NOT_ALLOWED"


def test_unknown_api_fails_closed():
    assert client.get("/api/member/wallet").status_code == 501


def test_authenticated_cookie_mutation_requires_origin():
    client.cookies.clear()
    client.cookies.set("pp_member_session", "dummy-session-token")
    response = client.post("/api/auth/logout")
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "ORIGIN_REQUIRED"
    client.cookies.clear()


def test_member_can_update_display_name_after_login():
    clear_db()
    client.cookies.clear()
    client.post("/api/auth/register", json={"email":"editprofile@example.com","display_name":"Old Name","password":"LongSecurePassword_123"})
    with TestingSessionLocal() as db:
        member = db.scalar(select(Member).where(Member.email_normalized == "editprofile@example.com"))
        member.status = "active"
        member.email_verified_at = datetime.now(timezone.utc)
        db.commit()
    assert client.post("/api/auth/login", json={"email":"editprofile@example.com","password":"LongSecurePassword_123"}).status_code == 200
    response = client.put("/api/member/profile", headers={"Origin":"http://testserver"}, json={"display_name":"  New   Display Name "})
    assert response.status_code == 200
    assert response.json()["data"]["display_name"] == "New Display Name"
    assert client.get("/api/member/profile").json()["data"]["display_name"] == "New Display Name"


def test_member_change_password_requires_current_password_and_revokes_sessions():
    clear_db()
    client.cookies.clear()
    client.post("/api/auth/register", json={"email":"changepw@example.com","display_name":"Change Password","password":"LongSecurePassword_123"})
    with TestingSessionLocal() as db:
        member = db.scalar(select(Member).where(Member.email_normalized == "changepw@example.com"))
        member.status = "active"
        member.email_verified_at = datetime.now(timezone.utc)
        db.commit()
    assert client.post("/api/auth/login", json={"email":"changepw@example.com","password":"LongSecurePassword_123"}).status_code == 200
    bad = client.post("/api/member/change-password", headers={"Origin":"http://testserver"}, json={"current_password":"WrongPassword_123","new_password":"AnotherSecurePassword_456"})
    assert bad.status_code == 400 and bad.json()["error"]["code"] == "CURRENT_PASSWORD_INVALID"
    changed = client.post("/api/member/change-password", headers={"Origin":"http://testserver"}, json={"current_password":"LongSecurePassword_123","new_password":"AnotherSecurePassword_456"})
    assert changed.status_code == 200
    assert client.get("/api/auth/session").json()["data"]["authenticated"] is False
    assert client.post("/api/auth/login", json={"email":"changepw@example.com","password":"LongSecurePassword_123"}).status_code == 401
    assert client.post("/api/auth/login", json={"email":"changepw@example.com","password":"AnotherSecurePassword_456"}).status_code == 200
def test_existing_member_session_is_denied_after_account_suspension():
    clear_db()
    client.cookies.clear()
    client.post("/api/auth/register",json={"email":"suspend@example.com","display_name":"Suspend User","password":"LongSecurePassword_123"})
    with TestingSessionLocal() as db:
        member=db.scalar(select(Member).where(Member.email_normalized=="suspend@example.com"))
        member.status="active"
        member.email_verified_at=datetime.now(timezone.utc)
        db.commit()
    assert client.post("/api/auth/login",json={"email":"suspend@example.com","password":"LongSecurePassword_123"}).status_code==200
    assert client.get("/api/member/profile").status_code==200
    with TestingSessionLocal() as db:
        member=db.scalar(select(Member).where(Member.email_normalized=="suspend@example.com"))
        member.status="suspended"
        db.commit()
    assert client.get("/api/member/profile").status_code==401
    assert client.get("/api/auth/session").json()["data"]["authenticated"] is False

