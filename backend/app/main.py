"""PionPerkasa API: persistent registration and cookie-backed member sessions."""
import hashlib
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, VerificationError
from fastapi import Depends, FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Member, MemberSession

SESSION_COOKIE = "pp_member_session"
SESSION_HOURS = 24
password_hasher = PasswordHasher()


class Settings(BaseSettings):
    api_allowed_origins: str = "https://pionperkasa.my.id,https://www.pionperkasa.my.id,https://member.pionperkasa.my.id"
    session_cookie_secure: bool = True
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def origins(self) -> list[str]:
        return [origin.strip() for origin in self.api_allowed_origins.split(",") if origin.strip()]


settings = Settings()
app = FastAPI(title="PionPerkasa API", version="0.2.0", docs_url=None, redoc_url=None)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "X-CSRF-Token", "Idempotency-Key"],
)


@app.middleware("http")
async def enforce_browser_origin(request: Request, call_next):
    origin = request.headers.get("origin")
    if request.method in {"POST", "PUT", "PATCH", "DELETE"} and origin and origin not in settings.origins:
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
    return db.get(Member, record.member_id)


@app.get("/health")
def health():
    return {"data": {"status": "ok", "service": "pionperkasa-api", "version": app.version}}


@app.get("/api/public/catalog")
def public_catalog():
    return {"data": [], "meta": {"count": 0, "configured": False}}


@app.post("/api/auth/register", status_code=201)
def register(payload: RegisterInput, db: Session = Depends(get_db)):
    existing = db.scalar(select(Member).where(Member.email_normalized == payload.email))
    if existing:
        return JSONResponse(status_code=409, content={"error": {"code": "EMAIL_EXISTS", "message": "Email sudah terdaftar."}})
    member = Member(
        id=str(uuid.uuid4()),
        email_normalized=payload.email,
        display_name=payload.display_name,
        password_hash=password_hasher.hash(payload.password),
        status="pending_verification",
        email_verified_at=None,
    )
    db.add(member)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return JSONResponse(status_code=409, content={"error": {"code": "EMAIL_EXISTS", "message": "Email sudah terdaftar."}})
    return {"data": {"id": member.id, "email": member.email_normalized, "display_name": member.display_name, "status": member.status}, "message": "Registrasi tercatat. Akun harus diverifikasi sebelum login."}


@app.post("/api/auth/login")
def login(payload: LoginInput, request: Request, response: Response, db: Session = Depends(get_db)):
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


@app.get("/api/{path:path}")
def protected_routes_not_ready(path: str):
    return JSONResponse(status_code=501, content={"error": {"code": "API_NOT_IMPLEMENTED", "message": "Endpoint ini belum tersedia."}})
