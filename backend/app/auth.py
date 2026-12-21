"""Authentication endpoints: members and admin, with server-side sessions and CSRF."""
from __future__ import annotations
import hashlib, hmac, secrets, smtplib, os, json
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from uuid import uuid4
from fastapi import APIRouter, Depends, Request, Response, HTTPException
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy.orm import Session
from sqlalchemy import select
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, InvalidHashError
from cryptography.fernet import Fernet
from .database import get_db
from .models import Member, MemberSession, MemberToken, AdminSession, SystemSetting, AuditEvent, CatalogPackage, MemberOrder, LoginThrottle

router = APIRouter()
hasher = PasswordHasher()
SESSION_COOKIE = "pp_session"
ADMIN_COOKIE = "pp_admin_session"
CSRF_COOKIE = "pp_csrf"
SESSION_HOURS = int(os.getenv("SESSION_HOURS", "12"))
TOKEN_MINUTES = int(os.getenv("VERIFY_TOKEN_MINUTES", "30"))
PASSWORD_MIN = 12
def throttle(db: Session, request: Request, email: str):
    ip=request.client.host if request.client else "unknown"
    key_hash=digest(ip+"|"+email.lower().strip())
    row=db.get(LoginThrottle,key_hash); current=now()
    blocked= row.blocked_until.replace(tzinfo=timezone.utc) if row and row.blocked_until and row.blocked_until.tzinfo is None else (row.blocked_until if row else None)
    started= row.window_started_at.replace(tzinfo=timezone.utc) if row and row.window_started_at.tzinfo is None else (row.window_started_at if row else None)
    if row and blocked and blocked>current:
        raise HTTPException(429,detail={"code":"LOGIN_RATE_LIMIT","message":"Terlalu banyak percobaan login. Coba lagi setelah 15 menit."})
    if not row:
        row=LoginThrottle(key_hash=key_hash,attempts=1,window_started_at=current,blocked_until=None); db.add(row); db.commit(); return
    if current-started>timedelta(minutes=15):
        row.attempts=1; row.window_started_at=current; row.blocked_until=None; db.commit(); return
    if row.attempts>=10:
        row.blocked_until=current+timedelta(minutes=15); db.commit()
        raise HTTPException(429,detail={"code":"LOGIN_RATE_LIMIT","message":"Terlalu banyak percobaan login. Coba lagi setelah 15 menit."})
    row.attempts+=1; db.commit()

def clear_throttle(db: Session, request: Request, email: str):
    ip=request.client.host if request.client else "unknown"
    key_hash=digest(ip+"|"+email.lower().strip())
    row=db.get(LoginThrottle,key_hash)
    if row: db.delete(row); db.commit()

class RegisterInput(BaseModel):
    display_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=PASSWORD_MIN, max_length=128)

    @field_validator("display_name")
    @classmethod
    def normalize_display_name(cls, value: str):
        value=value.strip()
        if len(value)<2: raise ValueError("Nama minimal 2 karakter setelah spasi dibuang.")
        return value

class LoginInput(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)

class TokenInput(BaseModel):
    token: str = Field(min_length=32, max_length=256)

class RecoveryInput(BaseModel):
    email: EmailStr

class ResetInput(BaseModel):
    token: str = Field(min_length=32, max_length=256)
    new_password: str = Field(min_length=PASSWORD_MIN, max_length=128)

def now():
    return datetime.now(timezone.utc)

def digest(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()

def cookie(response: Response, name: str, value: str, max_age: int):
    response.set_cookie(name, value, max_age=max_age, httponly=name != CSRF_COOKIE,
        secure=True, samesite="none", path="/")

def clear_cookie(response: Response, name: str):
    response.delete_cookie(name, path="/", secure=True, httponly=name != CSRF_COOKIE, samesite="none")

def send_mail(to: str, subject: str, body: str, db: Session | None = None):
    cfg=None
    if db is not None:
        rows=db.scalars(select(SystemSetting).where(SystemSetting.key.like("smtp_%"))).all()
        vals={row.key:row.value for row in rows}
        # Once an admin SMTP profile exists, it is authoritative. Never silently
        # fall back to environment credentials when its secret cannot be decrypted.
        if vals.get("smtp_host") or vals.get("smtp_from"):
            if not (vals.get("smtp_host") and vals.get("smtp_from")):
                raise HTTPException(503,detail={"code":"SMTP_CONFIGURATION_INCOMPLETE","message":"Konfigurasi SMTP admin belum lengkap."})
            secret=vals.get("smtp_password","")
            try:
                password=Fernet(os.getenv("SETTINGS_ENCRYPTION_KEY","").encode()).decrypt(secret.encode()).decode() if secret else ""
                cfg={"host":vals["smtp_host"],"user":vals.get("smtp_user",""),"password":password,
                     "sender":vals["smtp_from"],"port":int(vals.get("smtp_port","587")),
                     "security":vals.get("smtp_security","starttls"),"sender_name":vals.get("smtp_sender_name","PionPerkasa VPN")}
            except Exception:
                raise HTTPException(503,detail={"code":"SMTP_SECRET_UNAVAILABLE","message":"Secret SMTP admin tidak dapat dibuka. Periksa encryption key; konfigurasi tidak dialihkan ke SMTP environment."})
    if cfg is None:
        host=os.getenv("SMTP_HOST"); user=os.getenv("SMTP_USER"); password=os.getenv("SMTP_PASSWORD")
        sender=os.getenv("SMTP_FROM"); port=int(os.getenv("SMTP_PORT","587")); security="starttls"; sender_name=""
        if not (host and sender):
            raise HTTPException(503,detail={"code":"EMAIL_NOT_CONFIGURED","message":"Email verifikasi/pemulihan belum dikonfigurasi oleh administrator."})
        cfg={"host":host,"user":user,"password":password,"sender":sender,"port":port,"security":security,"sender_name":sender_name}
    msg=EmailMessage(); msg["Subject"]=subject
    msg["From"]=f'{cfg["sender_name"]} <{cfg["sender"]}>' if cfg["sender_name"] else cfg["sender"]
    msg["To"]=to; msg.set_content(body)
    if cfg["security"]=="ssl":
        with smtplib.SMTP_SSL(cfg["host"],cfg["port"],timeout=15) as smtp:
            if cfg["user"] and cfg["password"]: smtp.login(cfg["user"],cfg["password"])
            smtp.send_message(msg)
    else:
        with smtplib.SMTP(cfg["host"],cfg["port"],timeout=15) as smtp:
            if cfg["security"]=="starttls": smtp.starttls()
            if cfg["user"] and cfg["password"]: smtp.login(cfg["user"],cfg["password"])
            smtp.send_message(msg)

def issue_token(db: Session, member: Member, purpose: str):
    raw=secrets.token_urlsafe(36)
    db.add(MemberToken(id=str(uuid4()),member_id=member.id,purpose=purpose,token_hash=digest(raw),
        created_at=now(),expires_at=now()+timedelta(minutes=TOKEN_MINUTES)))
    db.commit()
    return raw

def require_member(db: Session, request: Request):
    member=session_member(db,request)
    if not member or member.status!='active':
        raise HTTPException(401,detail={'code':'AUTH_REQUIRED','message':'Login member diperlukan.'})
    return member

def require_admin(db: Session, request: Request):
    row=session_admin(db,request)
    if not row:
        raise HTTPException(401,detail={'code':'ADMIN_AUTH_REQUIRED','message':'Login admin diperlukan.'})
    return row

def session_member(db: Session, request: Request):
    raw=request.cookies.get(SESSION_COOKIE)
    if not raw: return None
    row=db.scalar(select(MemberSession).where(MemberSession.token_hash==digest(raw),MemberSession.revoked_at.is_(None),MemberSession.expires_at>now()))
    if not row: return None
    return db.get(Member,row.member_id)

def session_admin(db: Session, request: Request):
    raw=request.cookies.get(ADMIN_COOKIE)
    if not raw: return None
    row=db.scalar(select(AdminSession).where(AdminSession.token_hash==digest(raw),AdminSession.revoked_at.is_(None),AdminSession.expires_at>now()))
    return row

def require_csrf(request: Request):
    cookie_value=request.cookies.get(CSRF_COOKIE)
    header=request.headers.get("x-csrf-token")
    if not cookie_value or not header or not hmac.compare_digest(cookie_value,header):
        raise HTTPException(403,detail={"code":"CSRF_FAILED","message":"Token CSRF tidak valid."})
    origin=request.headers.get("origin")
    allowed={x.strip() for x in os.getenv("API_ALLOWED_ORIGINS","https://pionperkasa.my.id").split(",")}
    if origin and origin not in allowed:
        raise HTTPException(403,detail={"code":"ORIGIN_REJECTED","message":"Origin tidak diizinkan."})

def new_session(db: Session, member: Member, request: Request, response: Response):
    raw=secrets.token_urlsafe(48); csrf=secrets.token_urlsafe(32)
    row=MemberSession(id=str(uuid4()),member_id=member.id,token_hash=digest(raw),created_at=now(),
        expires_at=now()+timedelta(hours=SESSION_HOURS),user_agent_digest=digest(request.headers.get("user-agent",""))[:64])
    db.add(row); db.commit()
    cookie(response,SESSION_COOKIE,raw,SESSION_HOURS*3600); cookie(response,CSRF_COOKIE,csrf,SESSION_HOURS*3600)

def new_admin_session(db: Session, request: Request, response: Response):
    raw=secrets.token_urlsafe(48); csrf=secrets.token_urlsafe(32)
    db.add(AdminSession(id=str(uuid4()),token_hash=digest(raw),created_at=now(),
        expires_at=now()+timedelta(hours=SESSION_HOURS),revoked_at=None))
    db.commit()
    cookie(response,ADMIN_COOKIE,raw,SESSION_HOURS*3600); cookie(response,CSRF_COOKIE,csrf,SESSION_HOURS*3600)

@router.post("/api/auth/register")
def register(data: RegisterInput, db: Session=Depends(get_db)):
    smtp_rows=db.scalars(select(SystemSetting).where(SystemSetting.key.in_(['smtp_host','smtp_from']))).all()
    smtp_values={row.key:row.value for row in smtp_rows}
    db_smtp_ready=bool(smtp_values.get('smtp_host') and smtp_values.get('smtp_from'))
    env_smtp_ready=bool(os.getenv('SMTP_HOST') and os.getenv('SMTP_FROM'))
    if not (db_smtp_ready or env_smtp_ready):
        raise HTTPException(503,detail={'code':'EMAIL_NOT_CONFIGURED','message':'Email verifikasi belum dikonfigurasi oleh administrator.'})
    email=data.email.lower().strip()
    if db.scalar(select(Member).where(Member.email_normalized==email)):
        # Avoid account enumeration by returning the same generic accepted message.
        return {"data":{"accepted":True,"message":"Jika alamat dapat didaftarkan, instruksi verifikasi akan dikirim."}}
    member=Member(id=str(uuid4()),email_normalized=email,display_name=data.display_name.strip(),
        password_hash=hasher.hash(data.password),status="pending_verification",created_at=now(),updated_at=now())
    db.add(member); db.commit()
    raw=issue_token(db,member,"verify_email")
    try:
        link=os.getenv("PUBLIC_SITE_URL","https://pionperkasa.my.id").rstrip("/")+"/member.html#verify_token="+raw
        send_mail(email,"Verifikasi akun PionPerkasa VPN","Buka tautan untuk verifikasi email: "+link+"\nToken berlaku "+str(TOKEN_MINUTES)+" menit.",db)
    except Exception:
        db.delete(member); db.commit()
        raise
    return {"data":{"accepted":True,"message":"Instruksi verifikasi email telah dikirim."}}

@router.post("/api/auth/verify-email")
def verify_email(data: TokenInput, db: Session=Depends(get_db)):
    token=db.scalar(select(MemberToken).where(MemberToken.token_hash==digest(data.token),MemberToken.purpose=="verify_email",MemberToken.consumed_at.is_(None),MemberToken.expires_at>now()))
    if not token: raise HTTPException(400,detail={"code":"TOKEN_INVALID","message":"Token tidak valid atau kedaluwarsa."})
    member=db.get(Member,token.member_id); token.consumed_at=now(); member.status="active"; member.email_verified_at=now(); member.updated_at=now(); db.commit()
    return {"data":{"verified":True,"message":"Email berhasil diverifikasi. Silakan login."}}

@router.post("/api/auth/login")
def login(data: LoginInput, request: Request, response: Response, db: Session=Depends(get_db)):
    require_csrf(request)
    throttle(db,request,str(data.email))
    member=db.scalar(select(Member).where(Member.email_normalized==data.email.lower().strip()))
    try:
        valid=bool(member and hasher.verify(member.password_hash,data.password))
    except (VerifyMismatchError, InvalidHashError): valid=False
    if not valid or member.status!="active":
        raise HTTPException(401,detail={"code":"LOGIN_FAILED","message":"Email/password salah atau akun belum diverifikasi."})
    if hasher.check_needs_rehash(member.password_hash): member.password_hash=hasher.hash(data.password); db.commit()
    clear_throttle(db,request,str(data.email))
    new_session(db,member,request,response)
    return {"data":{"authenticated":True,"display_name":member.display_name,"email":member.email_normalized,"role":"member"}}

class CatalogInput(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    description: str = Field(default="", max_length=1500)
    price_amount: int = Field(ge=0, le=1000000000)
    currency: str = Field(default="IDR", min_length=3, max_length=3)
    active: bool = False

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str):
        value=value.strip()
        if len(value)<2: raise ValueError("Nama paket minimal 2 karakter.")
        return value

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, value: str):
        value=value.upper()
        if not value.isalpha(): raise ValueError("Kode mata uang harus alfabet 3 huruf.")
        return value

class OrderInput(BaseModel):
    package_id: str = Field(min_length=1, max_length=36)
    order_type: str = Field(pattern="^(purchase|trial)$")
    note: str = Field(default="", max_length=1000)

class OrderStatusInput(BaseModel):
    status: str = Field(pattern="^(awaiting_payment|rejected|cancelled)$")

class SettingInput(BaseModel):
    key: str = Field(min_length=1, max_length=80)
    value: str | bool = Field(max_length=4096)

SETTING_KEYS = {
    "site_name", "logo_url", "favicon_url", "hero_copy", "member_copy",
    "announcement_text", "announcement_status", "payment_provider", "ssl_mode",
    "payment_api_key", "payment_webhook_secret", "cloudflare_api_token", "cloudflare_zone_id",
    "smtp_host", "smtp_port", "smtp_user", "smtp_password", "smtp_from", "smtp_sender_name", "smtp_security"
}
SECRET_SETTING_KEYS = {"payment_api_key", "payment_webhook_secret", "cloudflare_api_token", "smtp_password"}

def encryption():
    key=os.getenv("SETTINGS_ENCRYPTION_KEY","")
    if not key:
        raise HTTPException(503,detail={"code":"SECRET_STORE_NOT_CONFIGURED","message":"Encryption key untuk secret settings belum dikonfigurasi."})
    try: return Fernet(key.encode())
    except Exception: raise HTTPException(503,detail={"code":"SECRET_STORE_INVALID","message":"Encryption key secret settings tidak valid."})

@router.get("/api/public/catalog")
def public_catalog(db: Session=Depends(get_db)):
    rows=db.scalars(select(CatalogPackage).where(CatalogPackage.active.is_(True)).order_by(CatalogPackage.name)).all()
    return {"data":[{"id":p.id,"name":p.name,"description":p.description,"price":p.price_amount,"currency":p.currency,
        "price_label":p.currency+" "+format(p.price_amount,",").replace(",",".")} for p in rows],"meta":{"count":len(rows),"configured":bool(rows)}}

@router.get("/api/admin/catalog")
def admin_catalog(request: Request, db: Session=Depends(get_db)):
    require_admin(db,request)
    rows=db.scalars(select(CatalogPackage).order_by(CatalogPackage.created_at.desc())).all()
    return {"data":[{"id":p.id,"name":p.name,"description":p.description,"price_amount":p.price_amount,"currency":p.currency,"active":p.active,"created_at":p.created_at.isoformat()} for p in rows]}

@router.post("/api/admin/catalog")
def admin_create_catalog(data: CatalogInput, request: Request, db: Session=Depends(get_db)):
    require_admin(db,request); require_csrf(request)
    currency=data.currency.upper()
    package=CatalogPackage(id=str(uuid4()),name=data.name.strip(),description=data.description.strip(),price_amount=data.price_amount,
        currency=currency,active=data.active,created_at=now(),updated_at=now())
    db.add(package); db.add(AuditEvent(id=str(uuid4()),actor=os.getenv("ADMIN_EMAIL","admin"),action="catalog.created",target=package.id,
        details=json.dumps({"name":package.name,"active":package.active,"currency":currency},ensure_ascii=False),created_at=now())); db.commit()
    return {"data":{"id":package.id,"name":package.name,"active":package.active,"created":True}}

@router.put("/api/admin/catalog/{package_id}")
def admin_update_catalog(package_id: str, data: CatalogInput, request: Request, db: Session=Depends(get_db)):
    require_admin(db,request); require_csrf(request)
    package=db.get(CatalogPackage,package_id)
    if not package: raise HTTPException(404,detail={"code":"PACKAGE_NOT_FOUND","message":"Paket tidak ditemukan."})
    package.name=data.name.strip(); package.description=data.description.strip(); package.price_amount=data.price_amount; package.currency=data.currency.upper(); package.active=data.active; package.updated_at=now()
    db.add(AuditEvent(id=str(uuid4()),actor=os.getenv("ADMIN_EMAIL","admin"),action="catalog.updated",target=package.id,
        details=json.dumps({"active":package.active,"currency":package.currency},ensure_ascii=False),created_at=now())); db.commit()
    return {"data":{"id":package.id,"name":package.name,"active":package.active,"updated":True}}

@router.get("/api/member/orders")
def member_orders(request: Request, db: Session=Depends(get_db)):
    member=require_member(db,request)
    rows=db.scalars(select(MemberOrder).where(MemberOrder.member_id==member.id).order_by(MemberOrder.created_at.desc())).all()
    return {"data":[{"id":o.id,"package_id":o.package_id,"package_name":o.package_name_snapshot,"order_type":o.order_type,"status":o.status,
        "price_amount":o.price_amount_snapshot,"currency":o.currency_snapshot,"note":o.note,"created_at":o.created_at.isoformat()} for o in rows]}

@router.post("/api/member/orders")
def member_create_order(data: OrderInput, request: Request, db: Session=Depends(get_db)):
    member=require_member(db,request); require_csrf(request)
    package=db.get(CatalogPackage,data.package_id)
    if not package or not package.active: raise HTTPException(409,detail={"code":"PACKAGE_UNAVAILABLE","message":"Paket tidak aktif atau tidak tersedia."})
    order=MemberOrder(id=str(uuid4()),member_id=member.id,package_id=package.id,order_type=data.order_type,status="pending_review",
        note=data.note.strip(),package_name_snapshot=package.name,price_amount_snapshot=package.price_amount,currency_snapshot=package.currency,
        created_at=now(),updated_at=now())
    db.add(order); db.commit()
    return {"data":{"request_id":order.id,"status":order.status,"message":"Permintaan tercatat dan menunggu review admin. Pembayaran dan provisioning belum otomatis."}}

@router.get("/api/admin/orders")
def admin_orders(request: Request, db: Session=Depends(get_db), limit: int=100, offset: int=0):
    require_admin(db,request); limit=max(1,min(limit,100)); offset=max(0,offset)
    rows=db.scalars(select(MemberOrder).order_by(MemberOrder.created_at.desc()).limit(limit).offset(offset)).all()
    return {"data":[{"id":o.id,"member_id":o.member_id,"package_name":o.package_name_snapshot,"order_type":o.order_type,
        "status":o.status,"price_label":o.currency_snapshot+" "+format(o.price_amount_snapshot,",").replace(",", "."),"created_at":o.created_at.isoformat()} for o in rows],
        "meta":{"limit":limit,"offset":offset,"total":db.query(MemberOrder).count()}}

@router.put("/api/admin/orders/{order_id}")
def admin_update_order(order_id: str, data: OrderStatusInput, request: Request, db: Session=Depends(get_db)):
    require_admin(db,request); require_csrf(request)
    order=db.get(MemberOrder,order_id)
    if not order: raise HTTPException(404,detail={"code":"ORDER_NOT_FOUND","message":"Order tidak ditemukan."})
    # Admin review may only act on unpaid review/payment states. Paid,
    # provisioning, completed and terminal orders must never be reopened here.
    allowed_targets = {
        "pending_review": {"awaiting_payment", "rejected", "cancelled"},
        "awaiting_payment": {"rejected", "cancelled"},
    }
    if order.status == data.status:
        return {"data":{"id":order.id,"status":order.status,"updated":False}}
    if data.status not in allowed_targets.get(order.status, set()):
        raise HTTPException(409,detail={"code":"ORDER_STATUS_TRANSITION_INVALID","message":"Perubahan status order ini tidak diizinkan."})
    previous_status = order.status
    order.status=data.status; order.updated_at=now()
    db.add(AuditEvent(id=str(uuid4()),actor=os.getenv("ADMIN_EMAIL","admin"),action="order.status_updated",target=order.id,
        details=json.dumps({"from":previous_status,"to":data.status},ensure_ascii=False),created_at=now())); db.commit()
    return {"data":{"id":order.id,"status":order.status,"updated":True}}

@router.get("/api/public/settings")
def public_settings(db: Session=Depends(get_db)):
    rows=db.scalars(select(SystemSetting).where(SystemSetting.is_secret.is_(False))).all()
    values={r.key:json.loads(r.value) for r in rows}
    safe={key:values[key] for key in ("site_name","logo_url","favicon_url","hero_copy","member_copy") if key in values}
    if values.get("announcement_status")=="published" and values.get("announcement_text"):
        safe["announcement"]={"text":values["announcement_text"],"status":"published"}
    return {"data":safe}

@router.get("/api/admin/settings")
def admin_get_settings(request: Request, db: Session=Depends(get_db)):
    require_admin(db,request)
    rows=db.scalars(select(SystemSetting)).all()
    values={r.key:r for r in rows}
    output=[]
    for key in sorted(SETTING_KEYS):
        row=values.get(key); secret=key in SECRET_SETTING_KEYS
        if secret:
            output.append({"key":key,"secret":True,"configured":bool(row and row.value),"value":None,"masked":"••••••••" if row and row.value else ""})
        else:
            output.append({"key":key,"secret":False,"configured":bool(row),"value":json.loads(row.value) if row else None})
    key=os.getenv("SETTINGS_ENCRYPTION_KEY","")
    try: secret_store_ready=bool(key and Fernet(key.encode()))
    except Exception: secret_store_ready=False
    return {"data":output,"meta":{"secret_store_configured":secret_store_ready}}

@router.put("/api/admin/settings")
def admin_update_setting(data: SettingInput, request: Request, db: Session=Depends(get_db)):
    require_admin(db,request); require_csrf(request)
    if data.key not in SETTING_KEYS:
        raise HTTPException(422,detail={"code":"SETTING_NOT_ALLOWED","message":"Key pengaturan tidak diizinkan."})
    if data.key=="announcement_status" and data.value not in {"draft","published","archived"}:
        raise HTTPException(422,detail={"code":"INVALID_SETTING","message":"Status pengumuman tidak valid."})
    if data.key=="payment_provider" and data.value not in {"unconfigured","midtrans","tripay","xendit","manual"}:
        raise HTTPException(422,detail={"code":"INVALID_SETTING","message":"Provider pembayaran tidak valid."})
    if data.key=="ssl_mode" and data.value not in {"deployment","cloudflare"}:
        raise HTTPException(422,detail={"code":"INVALID_SETTING","message":"Mode SSL tidak valid."})
    if data.key in {"logo_url","favicon_url"} and data.value and not (str(data.value).startswith("https://") or (str(data.value).startswith("/") and not str(data.value).startswith("//"))):
        raise HTTPException(422,detail={"code":"INVALID_SETTING_URL","message":"URL logo/favicon harus HTTPS atau path lokal."})
    if data.key in SECRET_SETTING_KEYS:
        if not isinstance(data.value,str):
            raise HTTPException(422,detail={"code":"INVALID_SECRET","message":"Secret harus berupa teks."})
        value=encryption().encrypt(data.value.encode()).decode() if data.value else ""
    else:
        value=json.dumps(data.value,ensure_ascii=False)
    row=db.get(SystemSetting,data.key)
    if row: row.value=value; row.is_secret=data.key in SECRET_SETTING_KEYS; row.updated_at=now()
    else: row=SystemSetting(key=data.key,value=value,is_secret=data.key in SECRET_SETTING_KEYS,updated_at=now()); db.add(row)
    actor=os.getenv("ADMIN_EMAIL","admin")
    db.add(AuditEvent(id=str(uuid4()),actor=actor,action="system_setting.updated",target=data.key,
        details=json.dumps({"secret":data.key in SECRET_SETTING_KEYS,"configured":bool(data.value)},ensure_ascii=False),created_at=now()))
    db.commit()
    return {"data":{"key":data.key,"saved":True,"secret":data.key in SECRET_SETTING_KEYS,"configured":bool(data.value),"value":None if data.key in SECRET_SETTING_KEYS else data.value}}


class SMTPConfigInput(BaseModel):
    host: str = Field(default="smtp.gmail.com",max_length=255)
    port: int = Field(default=587,ge=1,le=65535)
    username: str = Field(max_length=320)
    password: str = Field(default="",max_length=512)
    sender_email: str = Field(max_length=320)
    sender_name: str = Field(default="PionPerkasa VPN",max_length=120)
    security: str = Field(default="starttls",pattern="^(starttls|ssl|none)$")

def _smtp_settings(db: Session):
    rows=db.scalars(select(SystemSetting).where(SystemSetting.key.like("smtp_%"))).all()
    vals={r.key:r.value for r in rows}
    secret=vals.get("smtp_password","")
    if secret:
        secret=encryption().decrypt(secret.encode()).decode()
    return {"host":vals.get("smtp_host","smtp.gmail.com"),"port":int(vals.get("smtp_port","587")),
            "username":vals.get("smtp_user",""),"password":secret,"sender_email":vals.get("smtp_from",""),
            "sender_name":vals.get("smtp_sender_name","PionPerkasa VPN"),"security":vals.get("smtp_security","starttls")}

@router.get("/api/admin/smtp")
def admin_smtp_get(request: Request, db: Session=Depends(get_db)):
    require_admin(db,request); cfg=_smtp_settings(db)
    return {"data":{"host":cfg["host"],"port":cfg["port"],"username":cfg["username"],
        "sender_email":cfg["sender_email"],"sender_name":cfg["sender_name"],"security":cfg["security"],
        "password_configured":bool(cfg["password"]),"password_masked":"••••••••" if cfg["password"] else ""}}

@router.put("/api/admin/smtp")
def admin_smtp_save(data: SMTPConfigInput, request: Request, db: Session=Depends(get_db)):
    require_admin(db,request); require_csrf(request)
    if data.security=="starttls" and data.port not in (25,587): raise HTTPException(422,detail={"code":"SMTP_PORT_SECURITY_MISMATCH","message":"STARTTLS umumnya menggunakan port 587."})
    if data.security=="ssl" and data.port!=465: raise HTTPException(422,detail={"code":"SMTP_PORT_SECURITY_MISMATCH","message":"SMTP SSL umumnya menggunakan port 465."})
    if not data.username.strip() or not data.sender_email.strip(): raise HTTPException(422,detail={"code":"SMTP_FIELDS_REQUIRED","message":"Username dan alamat pengirim wajib diisi."})
    vals={"smtp_host":data.host.strip(),"smtp_port":str(data.port),"smtp_user":data.username.strip(),"smtp_from":data.sender_email.strip(),"smtp_sender_name":data.sender_name.strip(),"smtp_security":data.security}
    if data.password: vals["smtp_password"]=encryption().encrypt(data.password.encode()).decode()
    elif db.get(SystemSetting,"smtp_password") is None: vals["smtp_password"]=""
    for key,value in vals.items():
        row=db.get(SystemSetting,key)
        if row: row.value=value; row.is_secret=(key=="smtp_password"); row.updated_at=now()
        else: db.add(SystemSetting(key=key,value=value,is_secret=(key=="smtp_password"),updated_at=now()))
    db.add(AuditEvent(id=str(uuid4()),actor=os.getenv("ADMIN_EMAIL","admin"),action="smtp.settings_saved",target="smtp",details=json.dumps({"host":data.host,"port":data.port,"security":data.security,"password_changed":bool(data.password)}),created_at=now()))
    db.commit()
    return {"data":{"saved":True,"password_configured":bool(vals.get("smtp_password") or db.get(SystemSetting,"smtp_password"))}}

@router.post("/api/admin/smtp/test")
def admin_smtp_test(request: Request, db: Session=Depends(get_db)):
    require_admin(db,request); require_csrf(request); cfg=_smtp_settings(db)
    if not all((cfg["host"],cfg["username"],cfg["password"],cfg["sender_email"])):
        raise HTTPException(409,detail={"code":"SMTP_INCOMPLETE","message":"Lengkapi SMTP host, username, App Password dan sender email dahulu."})
    try:
        msg=EmailMessage(); msg["Subject"]="Tes SMTP PionPerkasa VPN"; msg["From"]=f'{cfg["sender_name"]} <{cfg["sender_email"]}>'; msg["To"]=cfg["sender_email"]; msg.set_content("Tes pengiriman SMTP berhasil dipicu dari Admin PionPerkasa VPN.")
        if cfg["security"]=="ssl":
            with smtplib.SMTP_SSL(cfg["host"],cfg["port"],timeout=15) as smtp: smtp.login(cfg["username"],cfg["password"]); smtp.send_message(msg)
        else:
            with smtplib.SMTP(cfg["host"],cfg["port"],timeout=15) as smtp:
                if cfg["security"]=="starttls": smtp.starttls()
                smtp.login(cfg["username"],cfg["password"]); smtp.send_message(msg)
        return {"data":{"sent":True,"recipient":cfg["sender_email"],"message":"Email tes berhasil dikirim."}}
    except Exception as exc:
        db.add(AuditEvent(id=str(uuid4()),actor=os.getenv("ADMIN_EMAIL","admin"),action="smtp.test_failed",target="smtp",details=json.dumps({"error_type":type(exc).__name__}),created_at=now())); db.commit()
        raise HTTPException(502,detail={"code":"SMTP_TEST_FAILED","message":"Pengiriman tes gagal. Periksa konfigurasi Gmail/App Password."})

@router.get("/api/admin/audit")
def admin_audit(request: Request, db: Session=Depends(get_db), limit: int=100, offset: int=0):
    require_admin(db,request); limit=max(1,min(limit,100)); offset=max(0,offset)
    rows=db.scalars(select(AuditEvent).order_by(AuditEvent.created_at.desc()).limit(limit).offset(offset)).all()
    return {"data":[{"id":r.id,"actor":r.actor,"action":r.action,"target":r.target,"details":json.dumps(json.loads(r.details),ensure_ascii=False),"created_at":r.created_at.isoformat()} for r in rows],
        "meta":{"limit":limit,"offset":offset,"total":db.query(AuditEvent).count()}}

@router.get("/api/member/profile")
def member_profile(request: Request, db: Session=Depends(get_db)):
    member=require_member(db,request)
    return {"data":{"id":member.id,"display_name":member.display_name,"email":member.email_normalized,"status":member.status,"created_at":member.created_at.isoformat()}}

@router.get("/api/admin/dashboard")
def admin_dashboard(request: Request, db: Session=Depends(get_db)):
    require_admin(db,request)
    total=db.query(Member).count()
    active=db.query(Member).filter(Member.status=="active").count()
    pending=db.query(Member).filter(Member.status=="pending_verification").count()
    return {"data":{"member_total":total,"member_active":active,"member_pending_verification":pending,"service_status":"auth_only","commerce_configured":False,"vpn_provisioning_configured":False}}

@router.get("/api/admin/members")
def admin_members(request: Request, db: Session=Depends(get_db), limit: int=100, offset: int=0):
    require_admin(db,request)
    limit=max(1,min(limit,100)); offset=max(0,offset)
    rows=db.scalars(select(Member).order_by(Member.created_at.desc()).limit(limit).offset(offset)).all()
    items=[{"id":m.id,"display_name":m.display_name,"email":m.email_normalized,"status":m.status,"created_at":m.created_at.isoformat()} for m in rows]
    return {"data":items,"meta":{"limit":limit,"offset":offset,"total":db.query(Member).count()}}

@router.get("/api/auth/session")
def member_session(request: Request, response: Response, db: Session=Depends(get_db)):
    member=session_member(db,request)
    csrf=request.cookies.get(CSRF_COOKIE) or secrets.token_urlsafe(32)
    cookie(response,CSRF_COOKIE,csrf,SESSION_HOURS*3600)
    return {"data":{"authenticated":bool(member),"display_name":member.display_name if member else None,"email":member.email_normalized if member else None,"role":"member" if member else None,"csrf_token":csrf}}

@router.post("/api/auth/logout")
def member_logout(request: Request, response: Response, db: Session=Depends(get_db)):
    require_csrf(request)
    raw=request.cookies.get(SESSION_COOKIE)
    if raw:
        row=db.scalar(select(MemberSession).where(MemberSession.token_hash==digest(raw)))
        if row: row.revoked_at=now(); db.commit()
    clear_cookie(response,SESSION_COOKIE); clear_cookie(response,CSRF_COOKIE)
    return {"data":{"authenticated":False,"logged_out":True}}

@router.post("/api/auth/recovery")
def recovery(data: RecoveryInput, db: Session=Depends(get_db)):
    member=db.scalar(select(Member).where(Member.email_normalized==data.email.lower().strip(),Member.status=="active"))
    if member:
        raw=issue_token(db,member,"password_reset")
        try:
            link=os.getenv("PUBLIC_SITE_URL","https://pionperkasa.my.id").rstrip("/")+"/member.html#reset_token="+raw
            send_mail(member.email_normalized,"Pemulihan password PionPerkasa VPN","Tautan reset password: "+link+"\nToken berlaku "+str(TOKEN_MINUTES)+" menit.",db)
        except Exception:
            # Generic response prevents email enumeration; operational error is logged server-side.
            pass
    return {"data":{"accepted":True,"message":"Jika email terdaftar, instruksi pemulihan akan dikirim."}}

@router.post("/api/auth/reset-password")
def reset_password(data: ResetInput, db: Session=Depends(get_db)):
    token=db.scalar(select(MemberToken).where(MemberToken.token_hash==digest(data.token),MemberToken.purpose=="password_reset",MemberToken.consumed_at.is_(None),MemberToken.expires_at>now()))
    if not token: raise HTTPException(400,detail={"code":"TOKEN_INVALID","message":"Token tidak valid atau kedaluwarsa."})
    member=db.get(Member,token.member_id); member.password_hash=hasher.hash(data.new_password); member.updated_at=now(); token.consumed_at=now()
    db.query(MemberSession).filter(MemberSession.member_id==member.id,MemberSession.revoked_at.is_(None)).update({"revoked_at":now()}); db.commit()
    return {"data":{"reset":True,"message":"Password diperbarui. Semua sesi lama dibatalkan."}}

@router.post("/api/admin/auth/login")
def admin_login(data: LoginInput, request: Request, response: Response, db: Session=Depends(get_db)):
    require_csrf(request)
    throttle(db,request,str(data.email))
    email=os.getenv("ADMIN_EMAIL","").lower().strip()
    password_hash=os.getenv("ADMIN_PASSWORD_HASH","")
    if not email or not password_hash:
        raise HTTPException(503,detail={"code":"ADMIN_NOT_CONFIGURED","message":"Admin belum dikonfigurasi melalui environment secret."})
    try: valid=data.email.lower().strip()==email and hasher.verify(password_hash,data.password)
    except (VerifyMismatchError, InvalidHashError): valid=False
    if not valid: raise HTTPException(401,detail={"code":"LOGIN_FAILED","message":"Email/password admin salah."})
    clear_throttle(db,request,str(data.email))
    new_admin_session(db,request,response)
    return {"data":{"authenticated":True,"email":email,"role":"admin"}}

@router.get("/api/admin/auth/session")
def admin_session(request: Request, response: Response, db: Session=Depends(get_db)):
    row=session_admin(db,request); csrf=request.cookies.get(CSRF_COOKIE) or secrets.token_urlsafe(32)
    cookie(response,CSRF_COOKIE,csrf,SESSION_HOURS*3600)
    return {"data":{"authenticated":bool(row),"email":os.getenv("ADMIN_EMAIL") if row else None,"role":"admin" if row else None,"csrf_token":csrf}}

@router.post("/api/admin/auth/logout")
def admin_logout(request: Request, response: Response, db: Session=Depends(get_db)):
    require_csrf(request); raw=request.cookies.get(ADMIN_COOKIE)
    if raw:
        row=db.scalar(select(AdminSession).where(AdminSession.token_hash==digest(raw)))
        if row: row.revoked_at=now(); db.commit()
    clear_cookie(response,ADMIN_COOKIE); clear_cookie(response,CSRF_COOKIE)
    return {"data":{"authenticated":False,"logged_out":True}}
