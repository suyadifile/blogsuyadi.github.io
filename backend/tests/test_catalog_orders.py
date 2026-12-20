import os
os.environ.setdefault("DATABASE_URL","sqlite:///./pytest-catalog-fallback.db")
from datetime import datetime,timezone,timedelta
from sqlalchemy import create_engine,select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from fastapi.testclient import TestClient
from argon2 import PasswordHasher
from app.database import get_db
from app.models import Base,AdminUser,AdminSession,AdminAuditEvent,CatalogProduct,Member,MemberOrder,MemberSession,MemberToken
from app.main import app, settings
settings.api_allowed_origins = "http://testserver"
from app import admin_auth

engine=create_engine("sqlite:///./ci-shared-tests.db",connect_args={"check_same_thread":False})
TestingSessionLocal=sessionmaker(bind=engine,autoflush=False,autocommit=False)
def override_db():
    db=TestingSessionLocal()
    try:yield db
    finally:db.close()
client=TestClient(app,headers={"Origin":"http://testserver"})
admin_auth.cfg.api_allowed_origins="http://testserver"
admin_auth.cfg.session_cookie_secure=False

def reset():
    client.cookies.clear()
    with TestingSessionLocal() as db:
        for model in [MemberOrder,AdminAuditEvent,CatalogProduct,AdminSession,AdminUser,MemberSession,MemberToken,Member]:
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
    assert client.post("/api/admin/catalog",json=product_payload()).status_code==409
    body=product_payload("draft");body["name"]="Changed"
    assert client.put("/api/admin/catalog/"+one["id"],json=body).status_code==200
    assert client.get("/api/public/catalog").json()["data"]==[]
    body=product_payload();body["slug"]="another-package"
    two=client.post("/api/admin/catalog",json=body).json()["data"]
    result=client.delete("/api/admin/catalog/"+two["id"])
    assert result.status_code==200 and result.json()["data"]["status"]=="inactive"

def test_member_order_requires_login_and_snapshots_price():
    reset();login_admin()
    p=client.post("/api/admin/catalog",json=product_payload()).json()["data"]
    client.post("/api/admin/auth/logout")
    assert client.post("/api/member/orders",json={"product_id":p["id"]}).status_code==401
    import secrets,hashlib,uuid
    raw=secrets.token_urlsafe(32)
    with TestingSessionLocal() as db:
        db.add(MemberSession(id=str(uuid.uuid4()),member_id="member-1",token_hash=hashlib.sha256(raw.encode()).hexdigest(),expires_at=datetime.now(timezone.utc)+timedelta(hours=2)))
        db.commit()
    client.cookies.set("pp_member_session",raw)
    order=client.post("/api/member/orders",json={"product_id":p["id"]})
    assert order.status_code==201 and order.json()["data"]["status"]=="pending_payment"
    assert order.json()["data"]["amount_minor"]==50000
    assert client.get("/api/member/orders").json()["data"][0]["order_number"]==order.json()["data"]["order_number"]
    assert client.get("/api/admin/orders").status_code==401


def test_order_snapshot_is_immutable_and_idempotency_key_reuses_order():
    reset(); login_admin()
    p=client.post("/api/admin/catalog",json=product_payload()).json()["data"]
    client.post("/api/admin/auth/logout")
    import secrets,hashlib,uuid,json
    raw=secrets.token_urlsafe(32)
    with TestingSessionLocal() as db:
        db.add(MemberSession(id=str(uuid.uuid4()),member_id="member-1",token_hash=hashlib.sha256(raw.encode()).hexdigest(),expires_at=datetime.now(timezone.utc)+timedelta(hours=2)))
        db.commit()
    client.cookies.set("pp_member_session",raw)
    headers={"Idempotency-Key":"order-create-test-key-0001"}
    first=client.post("/api/member/orders",json={"product_id":p["id"]},headers=headers)
    assert first.status_code==201
    order_id=first.json()["data"]["id"]
    snapshot=first.json()["data"]["product_snapshot"]
    assert snapshot["name"]=="VPN 30 Hari" and snapshot["price_minor"]==50000
    login_admin()  # Admin session was intentionally logged out before member order creation.
    changed=product_payload();changed["name"]="Changed package";changed["price_minor"]=75000
    # Existing order references freeze package terms; create a new product
    # rather than changing the catalog record under a purchase.
    assert client.put("/api/admin/catalog/"+p["id"],json=changed).status_code==409
    second=client.post("/api/member/orders",json={"product_id":p["id"]},headers=headers)
    assert second.status_code==201 and second.json()["data"]["id"]==order_id
    assert second.json()["data"]["amount_minor"]==50000
    assert second.json()["data"]["product_snapshot"]["name"]=="VPN 30 Hari"


def test_member_can_view_order_detail_and_cancel_pending_order():
    reset(); login_admin()
    product=client.post("/api/admin/catalog",json=product_payload()).json()["data"]
    client.post("/api/admin/auth/logout")
    import secrets,hashlib,uuid
    raw=secrets.token_urlsafe(32)
    with TestingSessionLocal() as db:
        db.add(MemberSession(id=str(uuid.uuid4()),member_id="member-1",token_hash=hashlib.sha256(raw.encode()).hexdigest(),expires_at=datetime.now(timezone.utc)+timedelta(hours=2)))
        db.commit()
    client.cookies.set("pp_member_session",raw)
    created=client.post("/api/member/orders",json={"product_id":product["id"]})
    assert created.status_code==201
    order_id=created.json()["data"]["id"]
    detail=client.get("/api/member/orders/"+order_id)
    assert detail.status_code==200 and detail.json()["data"]["id"]==order_id
    cancelled=client.post("/api/member/orders/"+order_id+"/cancel",headers={"Origin":"http://testserver"})
    assert cancelled.status_code==200 and cancelled.json()["data"]["status"]=="cancelled"
    again=client.post("/api/member/orders/"+order_id+"/cancel",headers={"Origin":"http://testserver"})
    assert again.status_code==409
    assert client.get("/api/member/orders/"+order_id).status_code==200
    client.cookies.clear()
    assert client.get("/api/member/orders/"+order_id).status_code==401
