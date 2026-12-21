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
    with TestClient(app,base_url="https://testserver") as test_client: yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)
    engine.dispose()

def csrf_headers(client,path):
    token=client.get(path).json()['data']['csrf_token']
    return {'X-CSRF-Token':token}

def test_health_reports_service(client):
    response=client.get("/health")
    assert response.status_code==200
    assert response.json()["data"]["status"]=="ok"

def test_database_readiness_endpoint(client):
    response=client.get("/health/ready")
    assert response.status_code==200
    assert response.json()["data"]["database"]=="reachable"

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
    response=client.post("/api/auth/login",json={"email":"missing@example.com","password":"long-not-real-password"},headers=csrf_headers(client,"/api/auth/session"))
    assert response.status_code==401
    assert response.json()["error"]["code"]=="LOGIN_FAILED"

def test_registration_requires_configured_email_delivery(client):
    response=client.post("/api/auth/register",json={"display_name":"Test User","email":"test@example.com","password":"a-very-long-test-password"})
    assert response.status_code==503
    assert response.json()["error"]["code"]=="EMAIL_NOT_CONFIGURED"

def test_admin_login_is_standard_password_and_fails_closed_if_unconfigured(client):
    response=client.post("/api/admin/auth/login",json={"email":"admin@example.com","password":"not-real"},headers=csrf_headers(client,"/api/admin/auth/session"))
    assert response.status_code==503
    assert response.json()["error"]["code"]=="ADMIN_NOT_CONFIGURED"

def test_logout_requires_csrf(client):
    response=client.post("/api/auth/logout")
    assert response.status_code==403
    assert response.json()["error"]["code"]=="CSRF_FAILED"

def test_member_wallet_requires_authentication(client):
    response=client.get("/api/member/wallet")
    assert response.status_code==401
    assert response.json()["error"]["code"]=="AUTH_REQUIRED"

def test_unknown_api_route_returns_not_implemented(client):
    response=client.get("/api/member/not-a-real-endpoint")
    assert response.status_code==501

def test_login_attempts_are_throttled(client):
    payload={"email":"throttle@example.com","password":"not-a-real-password"}
    for _ in range(10):
        response=client.post("/api/auth/login",json=payload,headers=csrf_headers(client,"/api/auth/session"))
        assert response.status_code==401
    response=client.post("/api/auth/login",json=payload,headers=csrf_headers(client,"/api/auth/session"))
    assert response.status_code==429
    assert response.json()["error"]["code"]=="LOGIN_RATE_LIMIT"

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

def test_public_settings_are_safe_and_available(client):
    response=client.get("/api/public/settings")
    assert response.status_code==200
    assert response.json()["data"]=={}

def test_admin_settings_are_protected_and_audited(client,monkeypatch):
    from argon2 import PasswordHasher
    monkeypatch.setenv("ADMIN_EMAIL","root@example.com")
    monkeypatch.setenv("ADMIN_PASSWORD_HASH",PasswordHasher().hash("strong-test-admin-password"))
    login=client.post("/api/admin/auth/login",json={"email":"root@example.com","password":"strong-test-admin-password"},headers=csrf_headers(client,"/api/admin/auth/session"))
    assert login.status_code==200
    session=client.get("/api/admin/auth/session")
    csrf=session.json()["data"]["csrf_token"]
    headers={"X-CSRF-Token":csrf,"Origin":"https://pionperkasa.my.id"}
    saved=client.put("/api/admin/settings",json={"key":"site_name","value":"PionPerkasa VPN"},headers=headers)
    assert saved.status_code==200
    settings=client.get("/api/admin/settings")
    site=next(item for item in settings.json()["data"] if item["key"]=="site_name")
    assert site["value"]=="PionPerkasa VPN"
    public=client.get("/api/public/settings").json()["data"]
    assert public["site_name"]=="PionPerkasa VPN"
    invalid=client.put("/api/admin/settings",json={"key":"logo_url","value":"javascript:alert(1)"},headers=headers)
    assert invalid.status_code==422
    audit=client.get("/api/admin/audit")
    assert audit.status_code==200
    assert len(audit.json()["data"])==1
    secret=client.put("/api/admin/settings",json={"key":"payment_api_key","value":"test-secret-value"},headers=headers)
    assert secret.status_code==503
    assert secret.json()["error"]["code"]=="SECRET_STORE_NOT_CONFIGURED"

def test_catalog_and_member_orders_are_protected(client):
    assert client.get("/api/admin/catalog").status_code==401
    assert client.get("/api/member/orders").status_code==401

def test_admin_can_publish_package_to_public_catalog(client,monkeypatch):
    from argon2 import PasswordHasher
    monkeypatch.setenv("ADMIN_EMAIL","root@example.com")
    monkeypatch.setenv("ADMIN_PASSWORD_HASH",PasswordHasher().hash("strong-test-admin-password"))
    login=client.post("/api/admin/auth/login",json={"email":"root@example.com","password":"strong-test-admin-password"},headers=csrf_headers(client,"/api/admin/auth/session"))
    assert login.status_code==200
    csrf=client.get("/api/admin/auth/session").json()["data"]["csrf_token"]
    headers={"X-CSRF-Token":csrf,"Origin":"https://pionperkasa.my.id"}
    created=client.post("/api/admin/catalog",json={"name":"Test Package","description":"Test catalog item","price_amount":125000,"currency":"IDR","active":True},headers=headers)
    assert created.status_code==200
    catalog=client.get("/api/public/catalog")
    assert catalog.status_code==200
    assert catalog.json()["data"][0]["name"]=="Test Package"
    assert catalog.json()["data"][0]["price_label"]=="IDR 125.000"
    updated=client.put("/api/admin/catalog/"+created.json()["data"]["id"],json={"name":"Test Package Updated","description":"updated","price_amount":135000,"currency":"IDR","active":True},headers={**headers,"Origin":"https://pionperkasa.my.id"})
    assert updated.status_code==200
    refreshed=client.get("/api/public/catalog").json()["data"]
    assert refreshed[0]["name"]=="Test Package Updated"
    assert refreshed[0]["price_label"]=="IDR 135.000"

def test_member_register_verify_login_and_logout_lifecycle(client,monkeypatch):
    sent=[]
    monkeypatch.setenv("SMTP_HOST","smtp.test.invalid")
    monkeypatch.setenv("SMTP_FROM","noreply@pionperkasa.test")
    monkeypatch.setattr("app.auth.send_mail",lambda to,subject,body,db=None:sent.append(body))
    register=client.post("/api/auth/register",json={"display_name":"Member Test","email":"member@example.com","password":"very-strong-member-password"})
    assert register.status_code==200
    assert len(sent)==1
    token=sent[0].split("#verify_token=")[1].split()[0]
    verified=client.post("/api/auth/verify-email",json={"token":token})
    assert verified.status_code==200
    assert verified.json()["data"]["verified"] is True
    reused=client.post("/api/auth/verify-email",json={"token":token})
    assert reused.status_code==400
    login=client.post("/api/auth/login",json={"email":"member@example.com","password":"very-strong-member-password"},headers=csrf_headers(client,"/api/auth/session"))
    assert login.status_code==200
    session=client.get("/api/auth/session")
    assert session.json()["data"]["authenticated"] is True
    csrf=session.json()["data"]["csrf_token"]
    logout=client.post("/api/auth/logout",headers={"X-CSRF-Token":csrf,"Origin":"https://pionperkasa.my.id"})
    assert logout.status_code==200
    assert client.get("/api/auth/session").json()["data"]["authenticated"] is False

def test_password_recovery_resets_password_and_revokes_sessions(client,monkeypatch):
    sent=[]
    monkeypatch.setenv("SMTP_HOST","smtp.test.invalid")
    monkeypatch.setenv("SMTP_FROM","noreply@pionperkasa.test")
    monkeypatch.setattr("app.auth.send_mail",lambda to,subject,body,db=None:sent.append(body))
    client.post("/api/auth/register",json={"display_name":"Recovery Test","email":"recovery@example.com","password":"old-very-strong-password"})
    verify_token=sent[0].split("#verify_token=")[1].split()[0]
    assert client.post("/api/auth/verify-email",json={"token":verify_token}).status_code==200
    assert client.post("/api/auth/login",json={"email":"recovery@example.com","password":"old-very-strong-password"},headers=csrf_headers(client,"/api/auth/session")).status_code==200
    assert client.get("/api/auth/session").json()["data"]["authenticated"] is True
    client.post("/api/auth/recovery",json={"email":"recovery@example.com"})
    reset_token=sent[1].split("#reset_token=")[1].split()[0]
    reset=client.post("/api/auth/reset-password",json={"token":reset_token,"new_password":"new-very-strong-password"})
    assert reset.status_code==200
    assert client.get("/api/auth/session").json()["data"]["authenticated"] is False
    assert client.post("/api/auth/login",json={"email":"recovery@example.com","password":"old-very-strong-password"},headers=csrf_headers(client,"/api/auth/session")).status_code==401
    assert client.post("/api/auth/login",json={"email":"recovery@example.com","password":"new-very-strong-password"},headers=csrf_headers(client,"/api/auth/session")).status_code==200

def test_admin_secret_setting_is_encrypted_and_masked(client,monkeypatch):
    from argon2 import PasswordHasher
    from cryptography.fernet import Fernet
    monkeypatch.setenv("ADMIN_EMAIL","root@example.com")
    monkeypatch.setenv("ADMIN_PASSWORD_HASH",PasswordHasher().hash("strong-test-admin-password"))
    monkeypatch.setenv("SETTINGS_ENCRYPTION_KEY",Fernet.generate_key().decode())
    assert client.post("/api/admin/auth/login",json={"email":"root@example.com","password":"strong-test-admin-password"},headers=csrf_headers(client,"/api/admin/auth/session")).status_code==200
    csrf=client.get("/api/admin/auth/session").json()["data"]["csrf_token"]
    headers={"X-CSRF-Token":csrf,"Origin":"https://pionperkasa.my.id"}
    secret="do-not-return-this-secret"
    saved=client.put("/api/admin/settings",json={"key":"payment_api_key","value":secret},headers=headers)
    assert saved.status_code==200
    settings=client.get("/api/admin/settings").json()["data"]
    item=next(x for x in settings if x["key"]=="payment_api_key")
    assert item["configured"] is True
    assert item["value"] is None
    assert item["masked"]=="••••••••"
    assert secret not in str(settings)

def test_member_order_request_uses_active_catalog_and_is_owned(client,monkeypatch):
    from argon2 import PasswordHasher
    sent=[]
    monkeypatch.setenv("SMTP_HOST","smtp.test.invalid")
    monkeypatch.setenv("SMTP_FROM","noreply@pionperkasa.test")
    monkeypatch.setattr("app.auth.send_mail",lambda to,subject,body,db=None:sent.append(body))
    admin=TestClient(app,base_url="https://testserver")
    monkeypatch.setenv("ADMIN_EMAIL","root@example.com")
    monkeypatch.setenv("ADMIN_PASSWORD_HASH",PasswordHasher().hash("strong-test-admin-password"))
    assert admin.post("/api/admin/auth/login",json={"email":"root@example.com","password":"strong-test-admin-password"},headers=csrf_headers(admin,"/api/admin/auth/session")).status_code==200
    admin_csrf=csrf_headers(admin,"/api/admin/auth/session")
    package=admin.post("/api/admin/catalog",json={"name":"Member Order Package","description":"approved test package","price_amount":50000,"currency":"IDR","active":True},headers={**admin_csrf,"Origin":"https://pionperkasa.my.id"})
    assert package.status_code==200
    register=client.post("/api/auth/register",json={"display_name":"Order Member","email":"order-member@example.com","password":"very-strong-order-password"})
    verify_token=sent[0].split("#verify_token=")[1].split()[0]
    assert client.post("/api/auth/verify-email",json={"token":verify_token}).status_code==200
    assert client.post("/api/auth/login",json={"email":"order-member@example.com","password":"very-strong-order-password"},headers=csrf_headers(client,"/api/auth/session")).status_code==200
    order=client.post("/api/member/orders",json={"package_id":package.json()["data"]["id"],"order_type":"purchase","note":"Test order"},headers={**csrf_headers(client,"/api/auth/session"),"Origin":"https://pionperkasa.my.id"})
    assert order.status_code==200
    assert order.json()["data"]["status"]=="pending_review"
    mine=client.get("/api/member/orders").json()["data"]
    assert len(mine)==1 and mine[0]["package_name"]=="Member Order Package"
    admin_orders=admin.get("/api/admin/orders").json()["data"]
    assert len(admin_orders)==1 and admin_orders[0]["status"]=="pending_review"
    update=admin.put("/api/admin/orders/"+order.json()["data"]["request_id"],json={"status":"awaiting_payment"},headers={**admin_csrf,"Origin":"https://pionperkasa.my.id"})
    assert update.status_code==200
    assert client.get("/api/member/orders").json()["data"][0]["status"]=="awaiting_payment"
    # Repeating the current status is idempotent and does not create another transition.
    same=admin.put("/api/admin/orders/"+order.json()["data"]["request_id"],json={"status":"awaiting_payment"},headers={**admin_csrf,"Origin":"https://pionperkasa.my.id"})
    assert same.status_code==200 and same.json()["data"]["updated"] is False
    # A reviewed terminal order cannot be reopened for payment.
    rejected=admin.put("/api/admin/orders/"+order.json()["data"]["request_id"],json={"status":"rejected"},headers={**admin_csrf,"Origin":"https://pionperkasa.my.id"})
    assert rejected.status_code==200 and rejected.json()["data"]["status"]=="rejected"
    reopen=admin.put("/api/admin/orders/"+order.json()["data"]["request_id"],json={"status":"awaiting_payment"},headers={**admin_csrf,"Origin":"https://pionperkasa.my.id"})
    assert reopen.status_code==409
    assert reopen.json()["error"]["code"]=="ORDER_STATUS_TRANSITION_INVALID"
    admin.close()

def test_admin_smtp_settings_are_protected_and_secret_is_masked(client,monkeypatch):
    from argon2 import PasswordHasher
    from cryptography.fernet import Fernet
    from app.models import SystemSetting
    monkeypatch.setenv("ADMIN_EMAIL","root@example.com")
    monkeypatch.setenv("ADMIN_PASSWORD_HASH",PasswordHasher().hash("strong-test-admin-password"))
    monkeypatch.setenv("SETTINGS_ENCRYPTION_KEY",Fernet.generate_key().decode())
    login=client.post("/api/admin/auth/login",json={"email":"root@example.com","password":"strong-test-admin-password"},headers=csrf_headers(client,"/api/admin/auth/session"))
    assert login.status_code==200
    csrf=client.get("/api/admin/auth/session").json()["data"]["csrf_token"]
    headers={"X-CSRF-Token":csrf,"Origin":"https://pionperkasa.my.id"}
    unauthenticated=TestClient(app,base_url="https://testserver")
    denied=unauthenticated.get("/api/admin/smtp")
    assert denied.status_code==401
    unauthenticated.close()
    saved=client.put("/api/admin/smtp",json={"host":"smtp.gmail.com","port":587,"username":"sender@gmail.com","password":"test-app-password","sender_email":"sender@gmail.com","sender_name":"PionPerkasa VPN","security":"starttls"},headers=headers)
    assert saved.status_code==200
    loaded=client.get("/api/admin/smtp")
    assert loaded.status_code==200
    assert loaded.json()["data"]["password_configured"] is True
    assert loaded.json()["data"]["password_masked"]=="••••••••"
    assert "test-app-password" not in loaded.text
    db=next(app.dependency_overrides[get_db]())
    row=db.get(SystemSetting,"smtp_password")
    assert row and row.is_secret and row.value!="test-app-password"
    db.close()
    audit=client.get("/api/admin/audit")
    assert audit.status_code==200
    assert any(x["action"]=="smtp.settings_saved" for x in audit.json()["data"])

def test_admin_smtp_rejects_bad_port_security_pair(client,monkeypatch):
    from argon2 import PasswordHasher
    monkeypatch.setenv("ADMIN_EMAIL","root@example.com")
    monkeypatch.setenv("ADMIN_PASSWORD_HASH",PasswordHasher().hash("strong-test-admin-password"))
    client.post("/api/admin/auth/login",json={"email":"root@example.com","password":"strong-test-admin-password"},headers=csrf_headers(client,"/api/admin/auth/session"))
    headers={"X-CSRF-Token":client.get("/api/admin/auth/session").json()["data"]["csrf_token"],"Origin":"https://pionperkasa.my.id"}
    response=client.put("/api/admin/smtp",json={"host":"smtp.gmail.com","port":465,"username":"sender@gmail.com","password":"","sender_email":"sender@gmail.com","sender_name":"PionPerkasa VPN","security":"starttls"},headers=headers)
    assert response.status_code==422



def test_manual_qris_topup_credits_wallet_once_after_admin_approval(client,monkeypatch):
    from argon2 import PasswordHasher
    sent=[]
    monkeypatch.setenv("SMTP_HOST","smtp.test.invalid")
    monkeypatch.setenv("SMTP_FROM","noreply@pionperkasa.test")
    monkeypatch.setattr("app.auth.send_mail",lambda to,subject,body,db=None:sent.append(body))
    monkeypatch.setenv("ADMIN_EMAIL","root@example.com")
    monkeypatch.setenv("ADMIN_PASSWORD_HASH",PasswordHasher().hash("strong-test-admin-password"))

    admin=TestClient(app,base_url="https://testserver")
    assert admin.post("/api/admin/auth/login",json={"email":"root@example.com","password":"strong-test-admin-password"},headers=csrf_headers(admin,"/api/admin/auth/session")).status_code==200
    admin_headers={"X-CSRF-Token":csrf_headers(admin,"/api/admin/auth/session")["X-CSRF-Token"],"Origin":"https://pionperkasa.my.id"}

    assert client.post("/api/auth/register",json={"display_name":"QRIS Member","email":"qris-member@example.com","password":"very-strong-qris-password"}).status_code==200
    token=sent[0].split("#verify_token=")[1].split()[0]
    assert client.post("/api/auth/verify-email",json={"token":token}).status_code==200
    assert client.post("/api/auth/login",json={"email":"qris-member@example.com","password":"very-strong-qris-password"},headers=csrf_headers(client,"/api/auth/session")).status_code==200
    member_headers={"X-CSRF-Token":csrf_headers(client,"/api/auth/session")["X-CSRF-Token"],"Origin":"https://pionperkasa.my.id"}

    submitted=client.post("/api/member/topups",json={"amount":75000,"payer_name":"QRIS Member","reference_note":"BANK-REF-123","proof_url":"https://proof.example/receipt.png"},headers=member_headers)
    assert submitted.status_code==200
    topup_id=submitted.json()["data"]["id"]
    assert client.get("/api/member/wallet").json()["data"]["balance"]==0

    approved=admin.post("/api/admin/topups/"+topup_id+"/review",json={"status":"approved","admin_note":"Transfer cocok dengan mutasi."},headers=admin_headers)
    assert approved.status_code==200
    assert approved.json()["data"]["credited_amount"]==75000
    duplicate=admin.post("/api/admin/topups/"+topup_id+"/review",json={"status":"approved","admin_note":"Review ulang."},headers=admin_headers)
    assert duplicate.status_code==409
    wallet=client.get("/api/member/wallet").json()["data"]
    assert wallet["balance"]==75000
    assert len([x for x in wallet["entries"] if x["kind"]=="qris_topup_credit" and x["reference"]==topup_id])==1
    admin.close()



def test_member_signup_uses_smtp_config_saved_in_admin_panel(client,monkeypatch):
    from argon2 import PasswordHasher
    from cryptography.fernet import Fernet
    sent=[]
    monkeypatch.delenv("SMTP_HOST",raising=False)
    monkeypatch.delenv("SMTP_FROM",raising=False)
    monkeypatch.setattr("app.auth.send_mail",lambda to,subject,body,db=None:sent.append((to,subject,body,db is not None)))
    monkeypatch.setenv("ADMIN_EMAIL","root@example.com")
    monkeypatch.setenv("ADMIN_PASSWORD_HASH",PasswordHasher().hash("strong-test-admin-password"))
    monkeypatch.setenv("SETTINGS_ENCRYPTION_KEY",Fernet.generate_key().decode())
    admin=TestClient(app,base_url="https://testserver")
    assert admin.post("/api/admin/auth/login",json={"email":"root@example.com","password":"strong-test-admin-password"},headers=csrf_headers(admin,"/api/admin/auth/session")).status_code==200
    headers={"X-CSRF-Token":csrf_headers(admin,"/api/admin/auth/session")["X-CSRF-Token"],"Origin":"https://pionperkasa.my.id"}
    saved=admin.put("/api/admin/smtp",json={"host":"smtp.gmail.com","port":587,"username":"sender@gmail.com","password":"app-password","sender_email":"sender@gmail.com","sender_name":"PionPerkasa VPN","security":"starttls"},headers=headers)
    assert saved.status_code==200
    register=client.post("/api/auth/register",json={"display_name":"SMTP Admin Config","email":"smtp-config-member@example.com","password":"very-strong-smtp-password"})
    assert register.status_code==200
    assert len(sent)==1
    assert sent[0][0]=="smtp-config-member@example.com" and sent[0][3] is True
    admin.close()


def test_saved_smtp_secret_failure_does_not_fallback_to_environment(client,monkeypatch):
    from argon2 import PasswordHasher
    from cryptography.fernet import Fernet
    sent=[]
    monkeypatch.setenv("ADMIN_EMAIL","root@example.com")
    monkeypatch.setenv("ADMIN_PASSWORD_HASH",PasswordHasher().hash("strong-test-admin-password"))
    key=Fernet.generate_key().decode()
    monkeypatch.setenv("SETTINGS_ENCRYPTION_KEY",key)
    monkeypatch.setenv("SMTP_HOST","smtp.env.invalid")
    monkeypatch.setenv("SMTP_FROM","env-sender@example.invalid")
    assert client.post("/api/admin/auth/login",json={"email":"root@example.com","password":"strong-test-admin-password"},headers=csrf_headers(client,"/api/admin/auth/session")).status_code==200
    headers={"X-CSRF-Token":csrf_headers(client,"/api/admin/auth/session")["X-CSRF-Token"],"Origin":"https://pionperkasa.my.id"}
    for setting,value in [("smtp_host","smtp.admin.invalid"),("smtp_from","admin-sender@example.invalid"),("smtp_password","admin-secret")]:
        assert client.put("/api/admin/settings",json={"key":setting,"value":value},headers=headers).status_code==200
    monkeypatch.delenv("SETTINGS_ENCRYPTION_KEY")
    monkeypatch.setattr("smtplib.SMTP",lambda *args,**kwargs:sent.append("env fallback used"))
    register=client.post("/api/auth/register",json={"display_name":"SMTP Failure Test","email":"smtp-fail@example.com","password":"very-strong-smtp-password"})
    assert register.status_code==503
    assert register.json()["error"]["code"]=="SMTP_SECRET_UNAVAILABLE"
    assert sent==[]


def test_wallet_order_payment_debits_once_and_does_not_claim_provisioning(client,monkeypatch):
    from argon2 import PasswordHasher
    from app.models import WalletLedger, Member
    from app.auth import now
    sent=[]
    monkeypatch.setenv("SMTP_HOST","smtp.test.invalid"); monkeypatch.setenv("SMTP_FROM","noreply@pionperkasa.test")
    monkeypatch.setattr("app.auth.send_mail",lambda to,subject,body,db=None:sent.append(body))
    monkeypatch.setenv("ADMIN_EMAIL","root@example.com"); monkeypatch.setenv("ADMIN_PASSWORD_HASH",PasswordHasher().hash("strong-test-admin-password"))
    admin=TestClient(app,base_url="https://testserver")
    assert admin.post("/api/admin/auth/login",json={"email":"root@example.com","password":"strong-test-admin-password"},headers=csrf_headers(admin,"/api/admin/auth/session")).status_code==200
    ah={"X-CSRF-Token":csrf_headers(admin,"/api/admin/auth/session")["X-CSRF-Token"],"Origin":"https://pionperkasa.my.id"}
    package=admin.post("/api/admin/catalog",json={"name":"Wallet Pay Test","description":"test","price_amount":50000,"currency":"IDR","active":True},headers=ah)
    assert package.status_code==200
    assert client.post("/api/auth/register",json={"display_name":"Wallet Pay","email":"wallet-pay@example.com","password":"very-strong-wallet-password"}).status_code==200
    token=sent[0].split("#verify_token=")[1].split()[0]
    assert client.post("/api/auth/verify-email",json={"token":token}).status_code==200
    assert client.post("/api/auth/login",json={"email":"wallet-pay@example.com","password":"very-strong-wallet-password"},headers=csrf_headers(client,"/api/auth/session")).status_code==200
    mh={"X-CSRF-Token":csrf_headers(client,"/api/auth/session")["X-CSRF-Token"],"Origin":"https://pionperkasa.my.id"}
    order=client.post("/api/member/orders",json={"package_id":package.json()["data"]["id"],"order_type":"purchase","note":""},headers=mh)
    oid=order.json()["data"]["request_id"]
    assert admin.put("/api/admin/orders/"+oid,json={"status":"awaiting_payment"},headers=ah).status_code==200
    assert client.post("/api/member/orders/"+oid+"/wallet-pay",headers=mh).status_code==409
    db=next(app.dependency_overrides[get_db]())
    member=db.query(Member).filter_by(email_normalized="wallet-pay@example.com").one()
    db.add(WalletLedger(id="test-wallet-credit-0001",member_id=member.id,amount_delta=75000,currency="IDR",kind="test_credit",reference="wallet-pay-fixture",created_at=now()))
    db.commit(); db.close()
    paid=client.post("/api/member/orders/"+oid+"/wallet-pay",headers=mh)
    assert paid.status_code==200 and paid.json()["data"]["paid"] is True
    assert paid.json()["data"]["provisioning_status"]=="queued"
    from app.models import ProvisioningJob
    db=next(app.dependency_overrides[get_db]())
    job=db.query(ProvisioningJob).filter_by(order_id=oid).one()
    assert job.status=="queued" and job.attempts==0
    db.close()
    status=client.get("/api/member/orders/"+oid+"/provisioning")
    assert status.status_code==200 and status.json()["data"]["status"]=="queued"
    admin_queue=admin.get("/api/admin/provisioning/jobs")
    assert admin_queue.status_code==200 and admin_queue.json()["data"][0]["order_id"]==oid
    repeated=client.post("/api/member/orders/"+oid+"/wallet-pay",headers=mh)
    assert repeated.status_code==200 and repeated.json()["data"]["duplicate"] is True
    db=next(app.dependency_overrides[get_db]())
    assert db.query(ProvisioningJob).filter_by(order_id=oid).count()==1
    db.close()
    wallet=client.get("/api/member/wallet").json()["data"]
    assert wallet["balance"]==25000
    assert len([x for x in wallet["entries"] if x["kind"]=="order_wallet_debit" and x["reference"]==oid])==1
    admin.close()


def test_provisioning_worker_no_adapter_leaves_job_queued(client):
    from app.models import Member, CatalogPackage, MemberOrder, ProvisioningJob, utcnow
    from app.provisioning_worker import run_one
    db=next(app.dependency_overrides[get_db]())
    member=Member(id="worker-member-1",email_normalized="worker@example.com",display_name="Worker",password_hash="x",status="active")
    package=CatalogPackage(id="worker-package-1",name="Worker Package",description="",price_amount=10000,currency="IDR",active=True)
    order=MemberOrder(id="worker-order-1",member_id=member.id,package_id=package.id,order_type="purchase",status="paid",note="",package_name_snapshot=package.name,price_amount_snapshot=package.price_amount,currency_snapshot="IDR")
    job=ProvisioningJob(id="worker-job-1",order_id=order.id,status="queued",attempts=0,created_at=utcnow(),updated_at=utcnow())
    db.add_all([member,package,order,job]); db.commit()
    factory=db.get_bind()
    TestingSession=sessionmaker(bind=factory,autoflush=False,autocommit=False)
    db.close()
    result=run_one(TestingSession,None)
    assert result["status"]=="adapter_not_configured"
    check=TestingSession()
    assert check.get(ProvisioningJob,"worker-job-1").status=="queued"
    check.close()


def test_provisioning_worker_reconciles_or_provisions_and_records_result(client):
    from app.models import Member, CatalogPackage, MemberOrder, ProvisioningJob, utcnow
    from app.provisioning_worker import run_one
    from app.provisioning_adapter import ProvisioningResult
    db=next(app.dependency_overrides[get_db]())
    member=Member(id="worker-member-2",email_normalized="worker2@example.com",display_name="Worker",password_hash="x",status="active")
    package=CatalogPackage(id="worker-package-2",name="Worker Package",description="",price_amount=10000,currency="IDR",active=True)
    order=MemberOrder(id="worker-order-2",member_id=member.id,package_id=package.id,order_type="purchase",status="paid",note="",package_name_snapshot=package.name,price_amount_snapshot=package.price_amount,currency_snapshot="IDR")
    job=ProvisioningJob(id="worker-job-2",order_id=order.id,status="queued",attempts=0,created_at=utcnow(),updated_at=utcnow())
    db.add_all([member,package,order,job]); db.commit()
    TestingSession=sessionmaker(bind=db.get_bind(),autoflush=False,autocommit=False); db.close()
    class Adapter:
        def __init__(self): self.provision_calls=0
        def lookup(self,job_id): return None
        def provision(self,request):
            self.provision_calls+=1
            return ProvisioningResult(external_account_id="panel-account-abc",expires_at="2027-01-21T00:00:00Z")
    adapter=Adapter()
    result=run_one(TestingSession,adapter)
    assert result["status"]=="succeeded" and adapter.provision_calls==1
    check=TestingSession(); saved=check.get(ProvisioningJob,"worker-job-2")
    assert saved.status=="succeeded" and saved.attempts==1
    assert saved.external_account_id=="panel-account-abc"
    assert saved.provisioned_expires_at=="2027-01-21T00:00:00Z"
    check.close()


def test_provisioning_worker_recovers_expired_processing_lease_via_lookup(client):
    from datetime import timedelta
    from sqlalchemy.orm import sessionmaker
    from app.models import Member, CatalogPackage, MemberOrder, ProvisioningJob, utcnow
    from app.provisioning_worker import run_one
    from app.provisioning_adapter import ProvisioningResult

    db=next(app.dependency_overrides[get_db]())
    member=Member(id="lease-member-1",email_normalized="lease@example.com",display_name="Lease",password_hash="x",status="active")
    package=CatalogPackage(id="lease-package-1",name="Lease Package",description="",price_amount=10000,currency="IDR",active=True)
    order=MemberOrder(id="lease-order-1",member_id=member.id,package_id=package.id,order_type="purchase",status="paid",note="",package_name_snapshot=package.name,price_amount_snapshot=package.price_amount,currency_snapshot="IDR")
    job=ProvisioningJob(id="lease-job-1",order_id=order.id,status="processing",attempts=1,created_at=utcnow()-timedelta(hours=2),updated_at=utcnow()-timedelta(hours=2),started_at=utcnow()-timedelta(hours=2))
    db.add_all([member,package,order,job]); db.commit()
    TestingSession=sessionmaker(bind=db.get_bind(),autoflush=False,autocommit=False); db.close()

    class Adapter:
        def __init__(self): self.lookups=0; self.provisions=0
        def lookup(self,job_id):
            self.lookups+=1
            return ProvisioningResult(external_account_id="recovered-panel-account",expires_at="2027-01-21T00:00:00Z")
        def provision(self,request):
            self.provisions+=1
            raise AssertionError("lookup result should prevent duplicate panel creation")

    adapter=Adapter()
    result=run_one(TestingSession,adapter,lease_timeout_seconds=60)
    assert result["status"]=="succeeded"
    assert adapter.lookups==1 and adapter.provisions==0
    check=TestingSession(); saved=check.get(ProvisioningJob,"lease-job-1")
    assert saved.status=="succeeded" and saved.attempts==2
    assert saved.external_account_id=="recovered-panel-account"
    check.close()


def test_provisioning_worker_fails_expired_lease_at_attempt_limit(client):
    from datetime import timedelta
    from sqlalchemy.orm import sessionmaker
    from app.models import Member, CatalogPackage, MemberOrder, ProvisioningJob, utcnow
    from app.provisioning_worker import run_one

    db=next(app.dependency_overrides[get_db]())
    member=Member(id="lease-limit-member",email_normalized="lease-limit@example.com",display_name="Lease Limit",password_hash="x",status="active")
    package=CatalogPackage(id="lease-limit-package",name="Lease Limit Package",description="",price_amount=10000,currency="IDR",active=True)
    order=MemberOrder(id="lease-limit-order",member_id=member.id,package_id=package.id,order_type="purchase",status="paid",note="",package_name_snapshot=package.name,price_amount_snapshot=package.price_amount,currency_snapshot="IDR")
    job=ProvisioningJob(id="lease-limit-job",order_id=order.id,status="processing",attempts=5,created_at=utcnow()-timedelta(hours=2),updated_at=utcnow()-timedelta(hours=2),started_at=utcnow()-timedelta(hours=2))
    db.add_all([member,package,order,job]); db.commit()
    TestingSession=sessionmaker(bind=db.get_bind(),autoflush=False,autocommit=False); db.close()

    class Adapter:
        def lookup(self,job_id): raise AssertionError("exhausted lease must not be claimed")
        def provision(self,request): raise AssertionError("exhausted lease must not be provisioned")

    result=run_one(TestingSession,Adapter(),max_attempts=5,lease_timeout_seconds=60)
    assert result["status"]=="queue_empty" and result["processed"] is False
    check=TestingSession(); saved=check.get(ProvisioningJob,"lease-limit-job")
    assert saved.status=="failed"
    assert saved.last_error=="worker_lease_expired_max_attempts"
    assert saved.completed_at is not None
    check.close()


def test_provisioning_worker_retries_adapter_failure_without_leaking_error_text(client):
    from sqlalchemy.orm import sessionmaker
    from app.models import Member, CatalogPackage, MemberOrder, ProvisioningJob, utcnow
    from app.provisioning_worker import run_one

    db=next(app.dependency_overrides[get_db]())
    member=Member(id="worker-fail-member",email_normalized="worker-fail@example.com",display_name="Worker Fail",password_hash="x",status="active")
    package=CatalogPackage(id="worker-fail-package",name="Worker Fail Package",description="",price_amount=10000,currency="IDR",active=True)
    order=MemberOrder(id="worker-fail-order",member_id=member.id,package_id=package.id,order_type="purchase",status="paid",note="",package_name_snapshot=package.name,price_amount_snapshot=package.price_amount,currency_snapshot="IDR")
    job=ProvisioningJob(id="worker-fail-job",order_id=order.id,status="queued",attempts=0,created_at=utcnow(),updated_at=utcnow())
    db.add_all([member,package,order,job]); db.commit()
    TestingSession=sessionmaker(bind=db.get_bind(),autoflush=False,autocommit=False); db.close()

    class Adapter:
        def lookup(self,job_id): return None
        def provision(self,request): raise RuntimeError("sensitive panel URL and credential must not be persisted")

    result=run_one(TestingSession,Adapter(),max_attempts=3)
    assert result["status"]=="retry_queued"
    check=TestingSession(); saved=check.get(ProvisioningJob,"worker-fail-job")
    assert saved.status=="queued" and saved.attempts==1
    assert saved.last_error=="adapter_error:RuntimeError"
    assert "credential" not in saved.last_error and "URL" not in saved.last_error
    check.close()
