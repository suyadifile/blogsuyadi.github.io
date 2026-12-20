import os
os.environ.setdefault("DATABASE_URL","sqlite:///./pytest-shared.db/./pytest-admin-fallback.db")

from datetime import datetime,timezone
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from fastapi.testclient import TestClient
from cryptography.fernet import Fernet
from argon2 import PasswordHasher

from app.database import get_db
from app.models import Base,AdminUser,AdminSession,SystemSetting,AdminAuditEvent
from app.main import app, settings
settings.api_allowed_origins = "http://testserver"
from app import admin_auth
from app.admin_auth import hasher as admin_hasher

engine=create_engine("sqlite:///./pytest-shared.db",connect_args={"check_same_thread":False})
TestingSessionLocal=sessionmaker(bind=engine,autoflush=False,autocommit=False)
def override_db():
    db=TestingSessionLocal()
    try: yield db
    finally: db.close()
client=TestClient(app,headers={"Origin":"http://testserver"})
admin_auth.cfg.admin_settings_encryption_key=Fernet.generate_key().decode()
admin_auth.cfg.session_cookie_secure=False
admin_auth.cfg.api_allowed_origins="http://testserver"

def reset():
    client.cookies.clear()
    with TestingSessionLocal() as db:
        db.query(SystemSetting).delete()
        db.query(AdminSession).delete()
        db.query(AdminUser).delete()
        db.commit()
        db.add(AdminUser(id="admin-1",email_normalized="owner@example.test",display_name="Owner",password_hash=admin_hasher.hash("test-admin-password-123"),status="active"))
        db.commit()

def test_admin_login_cookie_and_session():
    reset()
    r=client.post("/api/admin/auth/login",json={"email":"OWNER@example.test","password":"test-admin-password-123"})
    assert r.status_code==200 and r.json()["data"]["authenticated"] is True
    assert "pp_admin_session" in r.cookies
    assert client.get("/api/admin/auth/session").json()["data"]["authenticated"] is True

def test_smtp_settings_require_admin_and_hide_secret():
    reset()
    denied=client.get("/api/admin/auth/smtp")
    assert denied.status_code==401
    client.post("/api/admin/auth/login",json={"email":"owner@example.test","password":"test-admin-password-123"})
    saved=client.put("/api/admin/auth/smtp",json={"host":"smtp.example.test","port":587,"username":"smtp-user","password":"smtp-secret","from_email":"noreply@example.test","from_name":"Pion VPN","starttls":True})
    assert saved.status_code==200
    response=client.get("/api/admin/auth/smtp")
    assert response.status_code==200
    assert response.json()["data"]["password_configured"] is True
    assert "smtp-secret" not in response.text
    with TestingSessionLocal() as db:
        row=db.get(SystemSetting,"smtp.password")
        assert row and "smtp-secret" not in row.value_encrypted
        assert admin_auth.read_secret(db,"smtp.password")=="smtp-secret"

def test_smtp_test_calls_delivery_and_returns_real_result(monkeypatch):
    reset()
    client.post("/api/admin/auth/login",json={"email":"owner@example.test","password":"test-admin-password-123"})
    client.put("/api/admin/auth/smtp",json={"host":"smtp.example.test","port":587,"username":"","password":"","from_email":"noreply@example.test","from_name":"Pion VPN","starttls":True})
    called={}
    def fake_deliver(conf,recipient,subject,body):
        called.update(recipient=recipient,subject=subject,host=conf["host"])
    monkeypatch.setattr(admin_auth,"deliver",fake_deliver)
    result=client.post("/api/admin/auth/smtp/test",json={"recipient":"inbox@example.test"})
    assert result.status_code==200 and result.json()["data"]["sent"] is True
    assert called["recipient"]=="inbox@example.test" and called["host"]=="smtp.example.test"

    def fail_with_secret(conf,recipient,subject,body):
        raise RuntimeError("internal smtp host smtp-secret diagnostic")
    monkeypatch.setattr(admin_auth,"deliver",fail_with_secret)
    failed=client.post("/api/admin/auth/smtp/test",json={"recipient":"inbox@example.test"})
    assert failed.status_code==502
    assert "smtp-secret" not in failed.text and "internal smtp host" not in failed.text

def test_admin_logout_revokes_session():
    reset()
    client.post("/api/admin/auth/login",json={"email":"owner@example.test","password":"test-admin-password-123"})
    assert client.post("/api/admin/auth/logout").status_code==200
    assert client.get("/api/admin/auth/session").json()["data"]["authenticated"] is False


def test_admin_cookie_mutation_requires_origin():
    reset()
    client.post("/api/admin/auth/login",json={"email":"owner@example.test","password":"test-admin-password-123"})
    no_origin = TestClient(app)
    no_origin.cookies.update(client.cookies)
    response = no_origin.put("/api/admin/auth/smtp",json={"host":"smtp.example.test","port":587,"username":"","password":"","from_email":"noreply@example.test","from_name":"Pion VPN","starttls":True})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "ORIGIN_REQUIRED"
def test_admin_smtp_mutations_require_trusted_origin():
    reset()
    client.post("/api/admin/auth/login",json={"email":"owner@example.test","password":"test-admin-password-123"})
    no_origin = TestClient(app)
    no_origin.cookies.update(client.cookies)
    body={"host":"smtp.example.test","port":587,"username":"","password":"","from_email":"noreply@example.test","from_name":"Pion VPN","starttls":True}
    assert no_origin.put("/api/admin/auth/smtp",json=body).status_code==403
    assert no_origin.post("/api/admin/auth/smtp/test",json={"recipient":"inbox@example.test"}).status_code==403

