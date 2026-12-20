from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from sqlalchemy import create_engine
from fastapi.testclient import TestClient

from app.database import get_db
from app.models import Base, Member, MemberSession, MemberToken
from app.main import app, settings, password_hasher, token_digest, smtp_is_ready

engine = create_engine("sqlite:///./pytest-shared.db", connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
def override_db():
    db = SessionLocal()
    try: yield db
    finally: db.close()
app.dependency_overrides[get_db] = override_db
Base.metadata.create_all(engine)
client = TestClient(app)

def reset():
    with SessionLocal() as db:
        db.query(MemberToken).delete()
        db.query(MemberSession).delete()
        db.query(Member).delete()
        db.commit()

def active_member(email="recover@example.com"):
    with SessionLocal() as db:
        m = Member(id="test-member", email_normalized=email, display_name="Test Member",
                   password_hash=password_hasher.hash("OriginalSecurePassword_1"),
                   status="active", email_verified_at=datetime.now(timezone.utc))
        db.add(m); db.commit()

def test_register_requires_mail_configuration(monkeypatch):
    reset()
    monkeypatch.setattr("app.main.smtp_is_ready", lambda db: False)
    r = client.post("/api/auth/register", json={"email":"new@example.com","display_name":"New User","password":"SecurePassword_1234"})
    assert r.status_code == 503
    with SessionLocal() as db:
        assert db.scalar(select(Member).where(Member.email_normalized=="new@example.com")) is None

def test_verify_email_consumes_token_once(monkeypatch):
    reset()
    monkeypatch.setattr("app.main.smtp_is_ready", lambda db: True)
    monkeypatch.setattr(settings, "smtp_from_email", "noreply@example.com")
    sent = {}
    monkeypatch.setattr("app.main.send_email", lambda db, recipient, subject, body: (sent.update(body=body) or True))
    r = client.post("/api/auth/register", json={"email":"verify@example.com","display_name":"Verify User","password":"SecurePassword_1234"})
    assert r.status_code == 201
    raw = sent["body"].split("token=")[1]
    assert client.post("/api/auth/verify-email", json={"token":raw}).status_code == 200
    assert client.post("/api/auth/verify-email", json={"token":raw}).status_code == 400
    with SessionLocal() as db:
        m = db.scalar(select(Member).where(Member.email_normalized=="verify@example.com"))
        assert m.status == "active" and m.email_verified_at is not None
        t = db.scalar(select(MemberToken).where(MemberToken.token_hash==token_digest(raw)))
        assert t.consumed_at is not None

def test_password_reset_changes_hash_and_revokes_sessions(monkeypatch):
    reset(); active_member()
    monkeypatch.setattr("app.main.smtp_is_ready", lambda db: True)
    monkeypatch.setattr(settings, "smtp_host", "smtp.test")
    monkeypatch.setattr(settings, "smtp_from_email", "noreply@example.com")
    sent = {}
    monkeypatch.setattr("app.main.send_email", lambda db, recipient, subject, body: sent.setdefault("body", body) is None)
    with SessionLocal() as db:
        db.add(MemberSession(id="old-session",member_id="test-member",token_hash="a"*64,expires_at=datetime.now(timezone.utc)))
        db.commit()
    r = client.post("/api/auth/forgot-password", json={"email":"recover@example.com"})
    assert r.status_code == 200
    raw = sent["body"].split("token=")[1]
    r = client.post("/api/auth/reset-password", json={"token":raw,"password":"BrandNewSecurePassword_9"})
    assert r.status_code == 200
    assert client.post("/api/auth/reset-password", json={"token":raw,"password":"AnotherSecurePassword_9"}).status_code == 400
    with SessionLocal() as db:
        m = db.get(Member,"test-member")
        assert password_hasher.verify(m.password_hash,"BrandNewSecurePassword_9")
        s = db.get(MemberSession,"old-session")
        assert s.revoked_at is not None
