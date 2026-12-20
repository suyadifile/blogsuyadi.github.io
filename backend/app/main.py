"""PionPerkasa API: persistent registration and cookie-backed member sessions."""
import hashlib
import re
import secrets
import smtplib
import uuid
from email.message import EmailMessage
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, VerificationError
from fastapi import Depends, FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db, SessionLocal
from app.models import Member, MemberSession, MemberToken
from app.rate_limit import enforce_rate_limit

SESSION_COOKIE = "pp_member_session"
SESSION_HOURS = 24
password_hasher = PasswordHasher()


class Settings(BaseSettings):
    api_allowed_origins: str = "https://pionperkasa.my.id,https://www.pionperkasa.my.id,https://member.pionperkasa.my.id,https://admin.pionperkasa.my.id"
    session_cookie_secure: bool = True
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from_email: str = ""
    smtp_from_name: str = "PionPerkasa VPN"
    member_frontend_url: str = "https://member.pionperkasa.my.id"
    smtp_starttls: bool = True
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def mail_ready(self) -> bool:
        return bool(self.smtp_host and self.smtp_from_email)

    @property
    def origins(self) -> list[str]:
        return [origin.strip() for origin in self.api_allowed_origins.split(",") if origin.strip()]


settings = Settings()
app = FastAPI(title="PionPerkasa API", version="0.3.0", docs_url=None, redoc_url=None)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-CSRF-Token", "Idempotency-Key"],
)


@app.middleware("http")
async def enforce_browser_origin(request: Request, call_next):
    # Unsafe requests carrying an auth cookie are browser-session mutations.
    # Require a trusted Origin to mitigate CSRF; SameSite=Lax is defense-in-depth.
    unsafe = request.method in {"POST", "PUT", "PATCH", "DELETE"}
    origin = request.headers.get("origin")
    has_auth_cookie = bool(request.cookies.get(SESSION_COOKIE) or request.cookies.get("pp_admin_session"))
    if unsafe and has_auth_cookie and not origin:
        return JSONResponse(status_code=403, content={"error": {"code": "ORIGIN_REQUIRED", "message": "Origin wajib untuk permintaan yang memakai sesi browser."}})
    if unsafe and origin and origin not in settings.origins:
        return JSONResponse(status_code=403, content={"error": {"code": "ORIGIN_NOT_ALLOWED", "message": "Origin tidak diizinkan."}})
    return await call_next(request)


class RegisterInput(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    display_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=12, max_length=128)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        value = value.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
            raise ValueError("Format email tidak valid.")
        return value

    @field_validator("display_name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        value = " ".join(value.strip().split())
        if len(value) < 2:
            raise ValueError("Nama tampilan minimal 2 karakter.")
        return value


class LoginInput(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=128)



class EmailInput(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        value = value.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
            raise ValueError("Format email tidak valid.")
        return value

class TokenInput(BaseModel):
    token: str = Field(min_length=20, max_length=200)

class ResetPasswordInput(TokenInput):
    password: str = Field(min_length=12, max_length=128)


class ChangePasswordInput(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=12, max_length=128)


class ProfileUpdateInput(BaseModel):
    display_name: str = Field(min_length=2, max_length=120)

    @field_validator("display_name")
    @classmethod
    def clean_profile_name(cls, value: str) -> str:
        value = " ".join(value.strip().split())
        if len(value) < 2:
            raise ValueError("Nama tampilan minimal 2 karakter.")
        return value


def send_email(db: Session, recipient: str, subject: str, body: str) -> bool:
    """Send via admin-managed encrypted SMTP settings; secrets stay on backend."""
    try:
        from app.admin_auth import smtp_config, deliver
        config = smtp_config(db)
        if not config["host"] or not config["from_email"]:
            return False
        deliver(config, recipient, subject, body)
        return True
    except (OSError, smtplib.SMTPException, ValueError, RuntimeError):
        return False

def smtp_is_ready(db: Session) -> bool:
    try:
        from app.admin_auth import smtp_config
        config = smtp_config(db)
        return bool(config["host"] and config["from_email"])
    except RuntimeError:
        return False

def issue_token(db: Session, member: Member, purpose: str, lifetime: timedelta) -> str:
    raw = secrets.token_urlsafe(32)
    db.execute(update(MemberToken).where(MemberToken.member_id == member.id, MemberToken.purpose == purpose, MemberToken.consumed_at.is_(None)).values(consumed_at=datetime.now(timezone.utc)))
    db.add(MemberToken(id=str(uuid.uuid4()), member_id=member.id, purpose=purpose, token_hash=token_digest(raw), expires_at=datetime.now(timezone.utc) + lifetime))
    return raw

def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def session_member(request: Request, db: Session = Depends(get_db)) -> Member | None:
    raw = request.cookies.get(SESSION_COOKIE)
    if not raw:
        return None
    record = db.scalar(select(MemberSession).where(MemberSession.token_hash == token_digest(raw)))
    if not record or record.revoked_at:
        return None
    expires_at = record.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= datetime.now(timezone.utc):
        return None
    member = db.get(Member, record.member_id)
    # Re-check account state on every request so suspension or verification
    # changes take effect immediately, even for sessions issued earlier.
    if not member or member.status != "active" or member.email_verified_at is None:
        return None
    return member


@app.get("/health")
def health():
    return {"data": {"status": "ok", "service": "pionperkasa-api", "version": app.version}}




@app.post("/api/auth/register", status_code=201)
def register(payload: RegisterInput, request: Request, db: Session = Depends(get_db)):
    enforce_rate_limit(request, db, 'register', 5, 3600)
    if not smtp_is_ready(db):
        return JSONResponse(status_code=503, content={"error":{"code":"EMAIL_DELIVERY_UNAVAILABLE","message":"SMTP verifikasi belum dikonfigurasi; pendaftaran belum tersedia."}})
    if db.scalar(select(Member).where(Member.email_normalized == payload.email)):
        return JSONResponse(status_code=409, content={"error":{"code":"EMAIL_EXISTS","message":"Email sudah terdaftar."}})
    member = Member(id=str(uuid.uuid4()), email_normalized=payload.email, display_name=payload.display_name, password_hash=password_hasher.hash(payload.password), status="pending_verification", email_verified_at=None)
    db.add(member)
    try:
        db.flush()
        token = issue_token(db, member, "email_verification", timedelta(hours=24))
        url = f"{settings.member_frontend_url.rstrip('/')}/verify-email.html?token={token}"
        if not send_email(db, member.email_normalized, "Verifikasi akun PionPerkasa VPN", f"Halo {member.display_name}, verifikasi akun (berlaku 24 jam):\\n{url}"):
            db.rollback()
            return JSONResponse(status_code=503, content={"error":{"code":"EMAIL_SEND_FAILED","message":"Email gagal dikirim. Pendaftaran tidak disimpan."}})
        db.commit()
    except IntegrityError:
        db.rollback()
        return JSONResponse(status_code=409, content={"error":{"code":"EMAIL_EXISTS","message":"Email sudah terdaftar."}})
    return {"data":{"id":member.id,"email":member.email_normalized,"display_name":member.display_name,"status":member.status},"message":"Registrasi tercatat. Periksa inbox/spam untuk tautan verifikasi."}

@app.post("/api/auth/verify-email")
def verify_email(payload: TokenInput, request: Request, db: Session = Depends(get_db)):
    enforce_rate_limit(request, db, 'verify_email', 20, 600)
    token = db.scalar(select(MemberToken).where(MemberToken.token_hash == token_digest(payload.token), MemberToken.purpose == "email_verification"))
    if not token or token.consumed_at: return JSONResponse(status_code=400, content={"error":{"code":"INVALID_OR_USED_TOKEN","message":"Token tidak valid atau sudah digunakan."}})
    expiry = token.expires_at.replace(tzinfo=timezone.utc) if token.expires_at.tzinfo is None else token.expires_at
    if expiry <= datetime.now(timezone.utc): return JSONResponse(status_code=400, content={"error":{"code":"TOKEN_EXPIRED","message":"Token kedaluwarsa; minta tautan baru."}})
    member = db.get(Member, token.member_id)
    if not member: return JSONResponse(status_code=400, content={"error":{"code":"INVALID_TOKEN","message":"Token tidak valid."}})
    member.status, member.email_verified_at = "active", datetime.now(timezone.utc)
    token.consumed_at = datetime.now(timezone.utc)
    db.commit()
    return {"data":{"verified":True},"message":"Email berhasil diverifikasi. Silakan login."}

@app.post("/api/auth/resend-verification")
def resend_verification(payload: EmailInput, request: Request, db: Session = Depends(get_db)):
    enforce_rate_limit(request, db, 'resend_verification', 5, 3600)
    generic = {"data":{"accepted":True},"message":"Jika akun perlu verifikasi, email akan dikirim."}
    member = db.scalar(select(Member).where(Member.email_normalized == payload.email))
    if not member or member.status != "pending_verification" or not smtp_is_ready(db): return generic
    token = issue_token(db, member, "email_verification", timedelta(hours=24))
    url = f"{settings.member_frontend_url.rstrip('/')}/verify-email.html?token={token}"
    if send_email(db, member.email_normalized, "Verifikasi akun PionPerkasa VPN", f"Verifikasi (berlaku 24 jam):\\n{url}"): db.commit()
    else: db.rollback()
    return generic

@app.post("/api/auth/forgot-password")
def forgot_password(payload: EmailInput, request: Request, db: Session = Depends(get_db)):
    enforce_rate_limit(request, db, 'forgot_password', 5, 3600)
    generic = {"data":{"accepted":True},"message":"Jika email terdaftar, instruksi reset akan dikirim."}
    member = db.scalar(select(Member).where(Member.email_normalized == payload.email))
    if not member or member.status != "active" or not smtp_is_ready(db): return generic
    token = issue_token(db, member, "password_reset", timedelta(minutes=30))
    url = f"{settings.member_frontend_url.rstrip('/')}/reset-password.html?token={token}"
    if send_email(db, member.email_normalized, "Reset password PionPerkasa VPN", f"Reset password (berlaku 30 menit):\\n{url}"): db.commit()
    else: db.rollback()
    return generic

@app.post("/api/auth/reset-password")
def reset_password(payload: ResetPasswordInput, request: Request, db: Session = Depends(get_db)):
    enforce_rate_limit(request, db, 'reset_password', 10, 3600)
    token = db.scalar(select(MemberToken).where(MemberToken.token_hash == token_digest(payload.token), MemberToken.purpose == "password_reset"))
    if not token or token.consumed_at: return JSONResponse(status_code=400, content={"error":{"code":"INVALID_OR_USED_TOKEN","message":"Token reset tidak valid atau sudah digunakan."}})
    expiry = token.expires_at.replace(tzinfo=timezone.utc) if token.expires_at.tzinfo is None else token.expires_at
    if expiry <= datetime.now(timezone.utc): return JSONResponse(status_code=400, content={"error":{"code":"TOKEN_EXPIRED","message":"Token reset kedaluwarsa."}})
    member = db.get(Member, token.member_id)
    if not member or member.status != "active": return JSONResponse(status_code=400, content={"error":{"code":"INVALID_ACCOUNT","message":"Akun tidak valid."}})
    member.password_hash = password_hasher.hash(payload.password)
    token.consumed_at = datetime.now(timezone.utc)
    db.execute(update(MemberSession).where(MemberSession.member_id == member.id, MemberSession.revoked_at.is_(None)).values(revoked_at=datetime.now(timezone.utc)))
    db.commit()
    return {"data":{"password_reset":True},"message":"Password diubah dan seluruh sesi lama dicabut."}
@app.post("/api/auth/login")
def login(payload: LoginInput, request: Request, response: Response, db: Session = Depends(get_db)):
    enforce_rate_limit(request, db, 'member_login', 10, 600)
    email = payload.email.strip().lower()
    member = db.scalar(select(Member).where(Member.email_normalized == email))
    # Same response for unknown email and wrong password to reduce account enumeration.
    if not member:
        return JSONResponse(status_code=401, content={"error": {"code": "INVALID_CREDENTIALS", "message": "Email atau password salah."}})
    try:
        password_hasher.verify(member.password_hash, payload.password)
    except (VerifyMismatchError, VerificationError):
        return JSONResponse(status_code=401, content={"error": {"code": "INVALID_CREDENTIALS", "message": "Email atau password salah."}})
    if member.status != "active" or member.email_verified_at is None:
        return JSONResponse(status_code=403, content={"error": {"code": "EMAIL_NOT_VERIFIED", "message": "Akun belum diverifikasi. Login belum diizinkan."}})
    raw = secrets.token_urlsafe(32)
    record = MemberSession(
        id=str(uuid.uuid4()),
        member_id=member.id,
        token_hash=token_digest(raw),
        expires_at=datetime.now(timezone.utc) + timedelta(hours=SESSION_HOURS),
        user_agent_digest=token_digest(request.headers.get("user-agent", "")) if request.headers.get("user-agent") else None,
    )
    db.add(record)
    db.commit()
    response.set_cookie(SESSION_COOKIE, raw, max_age=SESSION_HOURS * 3600, httponly=True, secure=settings.session_cookie_secure, samesite="lax", path="/")
    return {"data": {"authenticated": True, "display_name": member.display_name, "email": member.email_normalized, "expires_in": SESSION_HOURS * 3600}}


@app.get("/api/auth/session")
def member_session(member: Member | None = Depends(session_member)):
    if not member:
        return {"data": {"authenticated": False}}
    return {"data": {"authenticated": True, "id": member.id, "email": member.email_normalized, "display_name": member.display_name, "status": member.status}}


@app.post("/api/auth/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    raw = request.cookies.get(SESSION_COOKIE)
    if raw:
        record = db.scalar(select(MemberSession).where(MemberSession.token_hash == token_digest(raw)))
        if record and not record.revoked_at:
            record.revoked_at = datetime.now(timezone.utc)
            db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/", httponly=True, secure=settings.session_cookie_secure, samesite="lax")
    return {"data": {"authenticated": False}, "message": "Sesi diakhiri."}


@app.get("/api/member/profile")
def member_profile(member: Member | None = Depends(session_member)):
    if not member:
        return JSONResponse(status_code=401, content={"error": {"code": "AUTH_REQUIRED", "message": "Login diperlukan untuk melihat profil."}})
    return {"data": {"id": member.id, "email": member.email_normalized, "display_name": member.display_name, "status": member.status, "created_at": member.created_at.isoformat() if member.created_at else None}}


from app.admin_auth import router as admin_auth_router
from app.catalog_orders import router as catalog_orders_router
app.include_router(admin_auth_router)
app.include_router(catalog_orders_router)

@app.get("/api/{path:path}")
def protected_routes_not_ready(path: str):
    return JSONResponse(status_code=501, content={"error": {"code": "API_NOT_IMPLEMENTED", "message": "Endpoint ini belum tersedia."}})
from app.admin_auth import router as admin_auth_router
from app.catalog_orders import router as catalog_orders_router
app.include_router(admin_auth_router)
app.include_router(catalog_orders_router)

@app.put("/api/member/profile")
def update_member_profile(payload: ProfileUpdateInput, request: Request, db: Session = Depends(get_db)):
    member = session_member(request, db)
    if not member or member.status != "active" or not member.email_verified_at:
        return JSONResponse(status_code=401, content={"error": {"code": "AUTH_REQUIRED", "message": "Login diperlukan."}})
    member.display_name = payload.display_name
    member.updated_at = datetime.now(timezone.utc)
    db.commit()
    return {"data": {"id": member.id, "email": member.email_normalized, "display_name": member.display_name}, "message": "Profil diperbarui."}


@app.post("/api/member/change-password")
def change_member_password(payload: ChangePasswordInput, request: Request, response: Response, db: Session = Depends(get_db)):
    enforce_rate_limit(request, db, "member_change_password", 5, 600)
    member = session_member(request, db)
    if not member or member.status != "active" or not member.email_verified_at:
        return JSONResponse(status_code=401, content={"error": {"code": "AUTH_REQUIRED", "message": "Login diperlukan."}})
    try:
        password_hasher.verify(member.password_hash, payload.current_password)
    except (VerifyMismatchError, VerificationError):
        return JSONResponse(status_code=400, content={"error": {"code": "CURRENT_PASSWORD_INVALID", "message": "Password saat ini salah."}})
    if payload.current_password == payload.new_password:
        return JSONResponse(status_code=400, content={"error": {"code": "PASSWORD_UNCHANGED", "message": "Password baru harus berbeda."}})
    now = datetime.now(timezone.utc)
    member.password_hash = password_hasher.hash(payload.new_password)
    db.execute(update(MemberSession).where(MemberSession.member_id == member.id, MemberSession.revoked_at.is_(None)).values(revoked_at=now))
    db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/", httponly=True, secure=settings.session_cookie_secure, samesite="lax")
    return {"data": {"password_changed": True, "authenticated": False}, "message": "Password diubah. Semua sesi dicabut; silakan login ulang."}
