"""Admin authentication and server-side SMTP settings. Secrets never leave backend."""
import hashlib
import secrets
import smtplib
import uuid
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, VerificationError
from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AdminSession, AdminUser, SystemSetting, AdminAuditEvent
from app.rate_limit import enforce_rate_limit

router = APIRouter(prefix="/api/admin/auth", tags=["admin-auth"])
COOKIE = "pp_admin_session"
SESSION_HOURS = 8
hasher = PasswordHasher()

class AdminSettings(BaseSettings):
    admin_settings_encryption_key: str = ""
    session_cookie_secure: bool = True
    api_allowed_origins: str = "https://pionperkasa.my.id,https://www.pionperkasa.my.id,https://member.pionperkasa.my.id,https://admin.pionperkasa.my.id"
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    @property
    def origins(self):
        return {x.strip() for x in self.api_allowed_origins.split(",") if x.strip()}

cfg = AdminSettings()

def digest(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()

def cipher() -> Fernet:
    if not cfg.admin_settings_encryption_key:
        raise RuntimeError("ADMIN_SETTINGS_ENCRYPTION_KEY belum dipasang pada backend.")
    try:
        return Fernet(cfg.admin_settings_encryption_key.encode())
    except Exception as exc:
        raise RuntimeError("ADMIN_SETTINGS_ENCRYPTION_KEY harus berupa Fernet key valid.") from exc

def save_secret(db: Session, key: str, value: str):
    row = db.get(SystemSetting, key)
    encrypted = cipher().encrypt(value.encode()).decode()
    if row:
        row.value_encrypted = encrypted
        row.updated_at = datetime.now(timezone.utc)
    else:
        db.add(SystemSetting(key=key, value_encrypted=encrypted, updated_at=datetime.now(timezone.utc)))

def read_secret(db: Session, key: str, default: str = "") -> str:
    row = db.get(SystemSetting, key)
    if not row: return default
    try: return cipher().decrypt(row.value_encrypted.encode()).decode()
    except InvalidToken as exc: raise RuntimeError("Data SMTP terenkripsi tidak dapat dibuka; periksa key VPS.") from exc

def require_admin_origin(request: Request):
    origin=request.headers.get("origin")
    if not origin or origin not in cfg.origins:
        from fastapi import HTTPException
        raise HTTPException(status_code=403,detail={"code":"ADMIN_ORIGIN_REQUIRED","message":"Origin browser admin harus valid untuk aksi ini."})

def admin_from_request(request: Request, db: Session) -> AdminUser | None:
    raw = request.cookies.get(COOKIE)
    if not raw: return None
    record = db.scalar(select(AdminSession).where(AdminSession.token_hash == digest(raw)))
    if not record or record.revoked_at: return None
    expiry = record.expires_at.replace(tzinfo=timezone.utc) if record.expires_at.tzinfo is None else record.expires_at
    if expiry <= datetime.now(timezone.utc): return None
    user = db.get(AdminUser, record.admin_id)
    return user if user and user.status == "active" else None

def require_admin(request: Request, db: Session = Depends(get_db)) -> AdminUser:
    user = admin_from_request(request, db)
    if not user:
        from fastapi import HTTPException
        raise HTTPException(status_code=401, detail={"code":"ADMIN_AUTH_REQUIRED","message":"Login admin diperlukan."})
    return user

class AdminLogin(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=128)
    @field_validator("email")
    @classmethod
    def normalize(cls, value): return value.strip().lower()

class SMTPConfig(BaseModel):
    host: str = Field(min_length=1, max_length=255)
    port: int = Field(ge=1, le=65535)
    username: str = Field(default="", max_length=255)
    password: str = Field(default="", max_length=2048)
    from_email: str = Field(min_length=3, max_length=320)
    from_name: str = Field(min_length=1, max_length=120)
    starttls: bool = True
    @field_validator("host")
    @classmethod
    def clean_host(cls, value): return value.strip()
    @field_validator("from_email")
    @classmethod
    def clean_email(cls, value): return value.strip().lower()

class SMTPTest(BaseModel):
    recipient: str = Field(min_length=3, max_length=320)
    @field_validator("recipient")
    @classmethod
    def clean_email(cls, value): return value.strip().lower()

def smtp_config(db: Session):
    return {
        "host": read_secret(db,"smtp.host"),
        "port": int(read_secret(db,"smtp.port","587")),
        "username": read_secret(db,"smtp.username"),
        "password": read_secret(db,"smtp.password"),
        "from_email": read_secret(db,"smtp.from_email"),
        "from_name": read_secret(db,"smtp.from_name","PionPerkasa VPN"),
        "starttls": read_secret(db,"smtp.starttls","true").lower()=="true",
    }

def deliver(config: dict, recipient: str, subject: str, body: str):
    if not config["host"] or not config["from_email"]:
        raise ValueError("SMTP host dan sender email wajib diisi.")
    msg=EmailMessage()
    msg["Subject"]=subject
    msg["From"]=f'{config["from_name"]} <{config["from_email"]}>'
    msg["To"]=recipient
    msg.set_content(body)
    with smtplib.SMTP(config["host"],config["port"],timeout=15) as server:
        server.ehlo()
        if config["starttls"]:
            server.starttls()
            server.ehlo()
        if config["username"]:
            server.login(config["username"],config["password"])
        server.send_message(msg)

@router.post("/login")
def login(payload: AdminLogin, request: Request, response: Response, db: Session=Depends(get_db)):
    enforce_rate_limit(request, db, 'admin_login', 10, 600)
    user=db.scalar(select(AdminUser).where(AdminUser.email_normalized==payload.email))
    if not user or user.status!="active":
        return JSONResponse(status_code=401,content={"error":{"code":"INVALID_CREDENTIALS","message":"Email atau password admin salah."}})
    try: hasher.verify(user.password_hash,payload.password)
    except (VerifyMismatchError,VerificationError):
        return JSONResponse(status_code=401,content={"error":{"code":"INVALID_CREDENTIALS","message":"Email atau password admin salah."}})
    raw=secrets.token_urlsafe(48)
    db.add(AdminSession(id=str(uuid.uuid4()),admin_id=user.id,token_hash=digest(raw),expires_at=datetime.now(timezone.utc)+timedelta(hours=SESSION_HOURS)))
    db.commit()
    response.set_cookie(COOKIE,raw,max_age=SESSION_HOURS*3600,httponly=True,secure=cfg.session_cookie_secure,samesite="strict",path="/")
    return {"data":{"authenticated":True,"email":user.email_normalized,"display_name":user.display_name,"expires_in":SESSION_HOURS*3600}}

@router.get("/session")
def session(request: Request, db: Session=Depends(get_db)):
    user=admin_from_request(request,db)
    return {"data":{"authenticated":bool(user),"email":user.email_normalized if user else None,"display_name":user.display_name if user else None}}

@router.post("/logout")
def logout(request: Request,response: Response,db: Session=Depends(get_db)):
    raw=request.cookies.get(COOKIE)
    if raw:
        record=db.scalar(select(AdminSession).where(AdminSession.token_hash==digest(raw)))
        if record and not record.revoked_at:
            record.revoked_at=datetime.now(timezone.utc)
            db.add(AdminAuditEvent(id=str(uuid.uuid4()),admin_id=record.admin_id,action="admin.logout",target_type="admin_session",target_id=record.id,outcome="success",detail="Admin session revoked.",created_at=datetime.now(timezone.utc)))
            db.commit()
    response.delete_cookie(COOKIE,path="/",httponly=True,secure=cfg.session_cookie_secure,samesite="strict")
    return {"data":{"authenticated":False},"message":"Sesi admin diakhiri."}

@router.get("/smtp")
def get_smtp(user: AdminUser=Depends(require_admin),db: Session=Depends(get_db)):
    conf=smtp_config(db)
    return {"data":{"host":conf["host"],"port":conf["port"],"username":conf["username"],"password_configured":bool(conf["password"]),"from_email":conf["from_email"],"from_name":conf["from_name"],"starttls":conf["starttls"]}}

@router.put("/smtp")
def put_smtp(payload: SMTPConfig, request: Request, user: AdminUser=Depends(require_admin), origin=Depends(require_admin_origin), db: Session=Depends(get_db)):
    # Empty password means preserve existing secret, never clear it accidentally.
    try:
        for key,value in [("smtp.host",payload.host),("smtp.port",str(payload.port)),("smtp.username",payload.username),("smtp.from_email",payload.from_email),("smtp.from_name",payload.from_name),("smtp.starttls",str(payload.starttls).lower())]:
            save_secret(db,key,value)
        if payload.password: save_secret(db,"smtp.password",payload.password)
        cipher()
        db.commit()
    except RuntimeError as exc:
        db.rollback()
        return JSONResponse(status_code=503,content={"error":{"code":"SETTINGS_ENCRYPTION_UNAVAILABLE","message":str(exc)}})
    return {"data":{"saved":True},"message":"Konfigurasi SMTP tersimpan terenkripsi di backend. Lakukan Test SMTP untuk memvalidasi koneksi."}

@router.post("/smtp/test")
def test_smtp(payload: SMTPTest,request: Request,user: AdminUser=Depends(require_admin),origin=Depends(require_admin_origin),db: Session=Depends(get_db)):
    enforce_rate_limit(request, db, 'smtp_test', 3, 3600)
    try:
        deliver(smtp_config(db),payload.recipient,"Test email PionPerkasa VPN","Email tes SMTP diminta dari Admin Panel. Jika email ini diterima, koneksi SMTP berhasil mengirim pesan.")
    except (OSError,smtplib.SMTPException,ValueError,RuntimeError):
        # Do not return raw SMTP exception text: it can disclose provider,
        # hostname, account, or transport diagnostics to a browser client.
        return JSONResponse(status_code=502,content={"error":{"code":"SMTP_TEST_FAILED","message":"Tes SMTP gagal. Periksa konfigurasi dan log server yang sudah disanitasi."}})
    db.add(AdminAuditEvent(id=str(uuid.uuid4()),admin_id=user.id,action="settings.smtp.test",target_type="smtp",target_id="test-send",outcome="success",detail="SMTP test send accepted by server.",created_at=datetime.now(timezone.utc)))
    db.commit()
    return {"data":{"sent":True,"recipient":payload.recipient},"message":"Server SMTP menerima pesan tes untuk dikirim. Periksa inbox dan folder spam penerima."}
