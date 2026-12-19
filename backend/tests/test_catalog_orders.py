"""Tests for catalog CRUD, audit entries and member order ownership."""
import os
os.environ.setdefault("DATABASE_URL","sqlite:///./pytest-catalog-fallback.db")

from datetime import datetime,timezone
from sqlalchemy import create_engine,select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from fastapi.testclient import TestClient
from argon2 import PasswordHasher

from app.database import get_db
from app.models import Base,AdminUser,AdminSession,AdminAuditEvent,CatalogProduct,Member,MemberOrder
from app.main import app
from app import admin_auth

engine=create_engine("sqlite://",connect_args={"check_same_thread":False},poolclass=StaticPool)
TestingSessionLocal=sessionmaker(bind=engine,autoflush=False,autocommit=False)
def override_db():
    db=TestingSessionLocal()
    try:yield db
    finally:db.close()
app.dependency_overrides[get_db]=override_db
Base.metadata.create_all(engine)
client=TestClient(app,headers={"Origin":"http://testserver"})
admin_auth.cfg.api_allowed_origins="http://testserver"
admin_auth.cfg.session_cookie_secure=False

def reset():
    client.cookies.clear()
    with TestingSessionLocal() as db:
        for model in [MemberOrder,AdminAuditEvent,CatalogProduct,AdminSession,AdminUser,Member]:
            db.query(model).delete()
        db.commit()
        db.add(AdminUser(id="admin-1",email_normalized="admin@example.test",display_name="Admin",password_hash=PasswordHasher().hash("secure-admin-password-123"),status="active"))
        db.add(Member(id="member-1",email_normalized="member@example.test",display_name="Member",password_hash=PasswordHasher().hash("secure-member-password-123"),status="active",email_verified_at=datetime.now(timezone.utc)))
        db.commit()

def login_admin():
    assert client.post("/api/admin/auth/login",json={"email":"admin@example.test","password":"secure-admin-password-123"}).status_code==200

def product_payload(status="active"):
    return {"slug":"vpn-30-hari","name":"VPN 30 Hari","label":"PionPerkasa","description":"Paket layanan 30 hari","currency":"IDR","price_minor":50000,"duration_days":30,"features":["Stabil","Support"],"status":status,"sort_order":1}

def test_public_catalog_empty_and_admin_only_create():
    reset()
    assert client.get("/api/public/catalog").json()["meta"]["configured"] is False
    denied=client.post("/api/admin/catalog",json=product_payload())
    assert denied.status_code==401
    login_admin()
    created=client.post("/api/admin/catalog",json=product_payload())
    assert created.status_code==201
    assert created.json()["data"]["price_label"]=="Rp50.000"
    assert len(client.get("/api/public/catalog").json()["data"])==1
    with TestingSessionLocal() as db:
        assert db.scalar(select(AdminAuditEvent).where(AdminAuditEvent.action=="catalog.create"))

def test_catalog_slug_conflict_update_and_soft_deactivate():
    reset();login_admin()
    one=client.post("/api/admin/catalog",json=product_payload()).json()["data"]
    duplicate=client.post("/api/admin/catalog",json=product_payload())
    assert duplicate.status_code==409
    body=product_payload("draft");body["name"]="Changed"
    assert client.put("/api/admin/catalog/"+one["id"],json=body).status_code==200
    assert client.get("/api/public/catalog").json()["data"]==[]
    inactive=product_payload("active")
    inactive["slug"]="another-package"
    two=client.post("/api/admin/catalog",json=inactive).json()["data"]
    result=client.delete("/api/admin/catalog/"+two["id"])
    assert result.status_code==200 and result.json()["data"]["status"]=="inactive"

def test_member_order_requires_login_and_snapshots_price():
    reset()
    login_admin()
    p=client.post("/api/admin/catalog",json=product_payload()).json()["data"]
    client.post("/api/admin/auth/logout")
    assert client.post("/api/member/orders",json={"product_id":p["id"]}).status_code==401
    # Create a member session directly to exercise order endpoint with a verified active account.
    import secrets,hashlib,uuid
    raw=secrets.token_urlsafe(32)
    with TestingSessionLocal() as db:
        db.add(AdminAuditEvent(id="test-event",admin_id=None,action="test",target_type="",target_id="",outcome="success",detail="",created_at=datetime.now(timezone.utc))) if False else None
        from app.models import MemberSession
        db.add(MemberSession(id=str(uuid.uuid4()),member_id="member-1",token_hash=hashlib.sha256(raw.encode()).hexdigest(),expires_at=datetime.now(timezone.utc).replace(microsecond=0)+__import__("datetime").timedelta(hours=2)))
        db.commit()
    client.cookies.set("pp_member_session",raw)
    order=client.post("/api/member/orders",json={"product_id":p["id"]})
    assert order.status_code==201 and order.json()["data"]["status"]=="pending_payment"
    assert order.json()["data"]["amount_minor"]==50000
    assert client.get("/api/member/orders").json()["data"][0]["order_number"]==order.json()["data"]["order_number"]
    assert client.get("/api/admin/orders").status_code==401
