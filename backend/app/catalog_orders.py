"""Admin catalog management and authenticated member order APIs."""
import hashlib
import json
import re
import secrets
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AdminAuditEvent, AdminUser, CatalogProduct, MemberOrder, Member, MemberSession
from app.admin_auth import require_admin, require_admin_origin

router = APIRouter(tags=["catalog-orders"])


class ProductInput(BaseModel):
    slug: str = Field(min_length=2, max_length=100)
    name: str = Field(min_length=2, max_length=160)
    label: str = Field(default="PionPerkasa VPN", max_length=120)
    description: str = Field(default="", max_length=4000)
    currency: str = Field(default="IDR", min_length=3, max_length=3)
    price_minor: int = Field(ge=0, le=10**12)
    duration_days: int = Field(ge=1, le=3650)
    features: list[str] = Field(default_factory=list, max_length=30)
    status: str = "draft"
    sort_order: int = Field(default=0, ge=-10000, le=10000)

    @field_validator("slug")
    @classmethod
    def slug_clean(cls, value):
        value = value.strip().lower()
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", value):
            raise ValueError("Slug hanya boleh huruf kecil, angka, dan tanda hubung.")
        return value

    @field_validator("currency")
    @classmethod
    def currency_clean(cls, value):
        value = value.strip().upper()
        if value != "IDR":
            raise ValueError("Saat ini katalog hanya mendukung IDR.")
        return value

    @field_validator("status")
    @classmethod
    def status_clean(cls, value):
        if value not in {"draft", "active", "inactive"}:
            raise ValueError("Status harus draft, active, atau inactive.")
        return value

    @field_validator("features")
    @classmethod
    def features_clean(cls, value):
        clean = [" ".join(x.strip().split()) for x in value if x.strip()]
        if any(len(x) > 180 for x in clean):
            raise ValueError("Setiap fitur maksimal 180 karakter.")
        return clean


def product_view(p: CatalogProduct):
    return {
        "id": p.id, "slug": p.slug, "name": p.name, "label": p.label,
        "description": p.description, "currency": p.currency,
        "price_minor": p.price_minor, "price_label": f"Rp{p.price_minor:,}".replace(",", "."),
        "duration_days": p.duration_days, "features": json.loads(p.features_json or "[]"),
        "status": p.status, "sort_order": p.sort_order,
        "created_at": p.created_at.isoformat() if p.created_at else None,
        "updated_at": p.updated_at.isoformat() if p.updated_at else None,
    }


def audit(db, admin, action, target_type, target_id, detail=""):
    db.add(AdminAuditEvent(id=str(uuid.uuid4()), admin_id=admin.id, action=action,
        target_type=target_type, target_id=target_id, outcome="success", detail=detail[:500],
        created_at=datetime.now(timezone.utc)))


def member_from_cookie(request: Request, db: Session):
    raw = request.cookies.get("pp_member_session")
    if not raw:
        return None
    record = db.scalar(select(MemberSession).where(MemberSession.token_hash == hashlib.sha256(raw.encode()).hexdigest()))
    if not record or record.revoked_at:
        return None
    expiry = record.expires_at.replace(tzinfo=timezone.utc) if record.expires_at.tzinfo is None else record.expires_at
    if expiry <= datetime.now(timezone.utc):
        return None
    member = db.get(Member, record.member_id)
    return member if member and member.status == "active" and member.email_verified_at else None


@router.get("/api/public/catalog")
def public_catalog(db: Session = Depends(get_db)):
    products = db.scalars(select(CatalogProduct).where(CatalogProduct.status == "active").order_by(CatalogProduct.sort_order, CatalogProduct.name)).all()
    return {"data": [product_view(p) for p in products], "meta": {"count": len(products), "configured": bool(products)}}


@router.get("/api/admin/catalog")
def admin_catalog(admin: AdminUser = Depends(require_admin), db: Session = Depends(get_db)):
    products = db.scalars(select(CatalogProduct).order_by(CatalogProduct.sort_order, CatalogProduct.name)).all()
    return {"data": [product_view(p) for p in products]}


@router.post("/api/admin/catalog", status_code=201)
def create_product(payload: ProductInput, request: Request, admin: AdminUser = Depends(require_admin), origin=Depends(require_admin_origin), db: Session = Depends(get_db)):
    p = CatalogProduct(id=str(uuid.uuid4()), slug=payload.slug, name=payload.name.strip(), label=payload.label.strip(),
        description=payload.description.strip(), currency=payload.currency, price_minor=payload.price_minor,
        duration_days=payload.duration_days, features_json=json.dumps(payload.features, ensure_ascii=False),
        status=payload.status, sort_order=payload.sort_order)
    db.add(p); audit(db, admin, "catalog.create", "catalog_product", p.id, p.slug)
    try:
        db.commit(); db.refresh(p)
    except IntegrityError:
        db.rollback(); raise HTTPException(status_code=409, detail={"code":"SLUG_EXISTS","message":"Slug paket sudah digunakan."})
    return {"data": product_view(p), "message":"Paket berhasil dibuat."}


@router.put("/api/admin/catalog/{product_id}")
def update_product(product_id: str, payload: ProductInput, admin: AdminUser = Depends(require_admin), origin=Depends(require_admin_origin), db: Session = Depends(get_db)):
    p = db.get(CatalogProduct, product_id)
    if not p: raise HTTPException(status_code=404, detail={"code":"PRODUCT_NOT_FOUND","message":"Paket tidak ditemukan."})
    # Keep catalog terms stable once orders reference this product. Create a
    # replacement product for changed price/terms; old order snapshots remain.
    existing_orders = db.scalars(select(MemberOrder).where(MemberOrder.product_id == p.id)).all()
    if existing_orders and p.status != "draft":
        raise HTTPException(status_code=409, detail={"code":"PRODUCT_HAS_ORDERS","message":"Paket sudah memiliki order. Nonaktifkan paket lama dan buat paket baru untuk mengubah harga atau ketentuan."})
    for key in ["slug","name","label","description","currency","price_minor","duration_days","status","sort_order"]:
        value=getattr(payload,key)
        setattr(p,key,value.strip() if isinstance(value,str) else value)
    p.features_json=json.dumps(payload.features,ensure_ascii=False)
    audit(db,admin,"catalog.update","catalog_product",p.id,p.slug)
    try: db.commit(); db.refresh(p)
    except IntegrityError: db.rollback(); raise HTTPException(status_code=409,detail={"code":"SLUG_EXISTS","message":"Slug paket sudah digunakan."})
    return {"data":product_view(p),"message":"Paket berhasil diperbarui."}


@router.delete("/api/admin/catalog/{product_id}")
def deactivate_product(product_id: str, admin: AdminUser = Depends(require_admin), origin=Depends(require_admin_origin), db: Session = Depends(get_db)):
    p=db.get(CatalogProduct,product_id)
    if not p: raise HTTPException(status_code=404,detail={"code":"PRODUCT_NOT_FOUND","message":"Paket tidak ditemukan."})
    p.status="inactive"; audit(db,admin,"catalog.deactivate","catalog_product",p.id,p.slug); db.commit()
    return {"data":product_view(p),"message":"Paket dinonaktifkan (soft delete)."}


class OrderInput(BaseModel):
    product_id: str = Field(min_length=1, max_length=36)


def order_view(o: MemberOrder):
    return {"id":o.id,"order_number":o.order_number,"product_id":o.product_id,"currency":o.currency,
        "product_snapshot":json.loads(o.product_snapshot_json or "{}"),"amount_minor":o.amount_minor,"amount_label":f"Rp{o.amount_minor:,}".replace(",","."),
        "status":o.status,"created_at":o.created_at.isoformat() if o.created_at else None}


@router.post("/api/member/orders", status_code=201)
def create_order(payload: OrderInput, request: Request, db: Session = Depends(get_db)):
    raw_idempotency = request.headers.get("Idempotency-Key", "").strip()
    if raw_idempotency and (len(raw_idempotency) < 8 or len(raw_idempotency) > 200):
        raise HTTPException(status_code=400, detail={"code":"INVALID_IDEMPOTENCY_KEY","message":"Idempotency-Key harus 8-200 karakter."})
    member=member_from_cookie(request,db)
    if not member: raise HTTPException(status_code=401,detail={"code":"AUTH_REQUIRED","message":"Login member diperlukan."})
    key_digest=hashlib.sha256(raw_idempotency.encode()).hexdigest() if raw_idempotency else None
    if key_digest:
        prior=db.scalar(select(MemberOrder).where(MemberOrder.member_id==member.id,MemberOrder.idempotency_key_digest==key_digest))
        if prior:
            return {"data":order_view(prior),"message":"Order sebelumnya dikembalikan untuk Idempotency-Key yang sama."}
    product=db.get(CatalogProduct,payload.product_id)
    if not product or product.status!="active": raise HTTPException(status_code=404,detail={"code":"PRODUCT_UNAVAILABLE","message":"Paket tidak tersedia."})
    snapshot={"product_id":product.id,"slug":product.slug,"name":product.name,"label":product.label,"description":product.description,"currency":product.currency,"price_minor":product.price_minor,"duration_days":product.duration_days,"features":json.loads(product.features_json or "[]"),"captured_at":datetime.now(timezone.utc).isoformat()}
    order=MemberOrder(id=str(uuid.uuid4()),member_id=member.id,product_id=product.id,
        order_number="PP-"+secrets.token_hex(6).upper(),currency=product.currency,amount_minor=product.price_minor,
        product_snapshot_json=json.dumps(snapshot,ensure_ascii=False,separators=(",",":")),idempotency_key_digest=key_digest,
        status="pending_payment",created_at=datetime.now(timezone.utc))
    db.add(order); db.commit(); db.refresh(order)
    return {"data":order_view(order),"message":"Order dibuat. Menunggu pembayaran terverifikasi."}


@router.get("/api/member/orders")
def member_orders(request: Request, db: Session = Depends(get_db)):
    member=member_from_cookie(request,db)
    if not member: raise HTTPException(status_code=401,detail={"code":"AUTH_REQUIRED","message":"Login member diperlukan."})
    orders=db.scalars(select(MemberOrder).where(MemberOrder.member_id==member.id).order_by(MemberOrder.created_at.desc())).all()
    return {"data":[order_view(o) for o in orders]}


@router.get("/api/admin/orders")
def admin_orders(admin: AdminUser = Depends(require_admin), origin=Depends(require_admin_origin), db: Session = Depends(get_db)):
    orders=db.scalars(select(MemberOrder).order_by(MemberOrder.created_at.desc()).limit(500)).all()
    return {"data":[order_view(o) for o in orders]}


@router.get("/api/member/orders/{order_id}")
def member_order_detail(order_id: str, request: Request, db: Session = Depends(get_db)):
    member = member_from_cookie(request, db)
    if not member:
        raise HTTPException(status_code=401, detail={"code":"AUTH_REQUIRED","message":"Login member diperlukan."})
    order = db.scalar(select(MemberOrder).where(MemberOrder.id == order_id, MemberOrder.member_id == member.id))
    if not order:
        raise HTTPException(status_code=404, detail={"code":"ORDER_NOT_FOUND","message":"Order tidak ditemukan."})
    return {"data": order_view(order)}


@router.post("/api/member/orders/{order_id}/cancel")
def cancel_member_order(order_id: str, request: Request, db: Session = Depends(get_db)):
    member = member_from_cookie(request, db)
    if not member:
        raise HTTPException(status_code=401, detail={"code":"AUTH_REQUIRED","message":"Login member diperlukan."})
    order = db.scalar(select(MemberOrder).where(MemberOrder.id == order_id, MemberOrder.member_id == member.id))
    if not order:
        raise HTTPException(status_code=404, detail={"code":"ORDER_NOT_FOUND","message":"Order tidak ditemukan."})
    if order.status != "pending_payment":
        raise HTTPException(status_code=409, detail={"code":"ORDER_NOT_CANCELLABLE","message":"Hanya order yang menunggu pembayaran yang dapat dibatalkan."})
    order.status = "cancelled"
    db.commit()
    return {"data": order_view(order), "message":"Order dibatalkan. Tidak ada pembayaran yang diproses."}
