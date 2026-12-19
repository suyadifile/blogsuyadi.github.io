"""Admin-only catalog CRUD, audited actions and member order creation/listing."""
import json
import re
import uuid
import secrets
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AdminAuditEvent, AdminUser, CatalogProduct, MemberOrder, Member, MemberSession
from app.admin_auth import require_admin, require_admin_origin


router=APIRouter(tags=["catalog-orders"])

def session_member(request:Request,db:Session):
    from app.models import MemberSession
    import hashlib
    raw=request.cookies.get("pp_member_session")
    if not raw:return None
    row=db.scalar(select(MemberSession).where(MemberSession.token_hash==hashlib.sha256(raw.encode()).hexdigest()))
    if not row or row.revoked_at:return None
    expiry=row.expires_at.replace(tzinfo=timezone.utc) if row.expires_at.tzinfo is None else row.expires_at
    if expiry<=datetime.now(timezone.utc):return None
    return db.get(Member,row.member_id)

def audit(db:Session,admin:AdminUser,action:str,target_type:str="",target_id:str="",detail:str=""):
    db.add(AdminAuditEvent(id=str(uuid.uuid4()),admin_id=admin.id,action=action,target_type=target_type,target_id=target_id,outcome="success",detail=detail[:500],created_at=datetime.now(timezone.utc)))

def format_price(minor:int,currency:str):
    if currency=="IDR": return "Rp"+f"{minor:,}".replace(",",".")
    return f"{currency} {minor/100:.2f}"

def public_product(p:CatalogProduct):
    return {"id":p.id,"slug":p.slug,"name":p.name,"label":p.label,"description":p.description,"currency":p.currency,"price_minor":p.price_minor,"price_label":format_price(p.price_minor,p.currency),"duration_days":p.duration_days,"features":json.loads(p.features_json or "[]"),"status":p.status,"sort_order":p.sort_order}

class ProductInput(BaseModel):
    slug:str=Field(min_length=2,max_length=100)
    name:str=Field(min_length=2,max_length=160)
    label:str=Field(default="PionPerkasa VPN",max_length=120)
    description:str=Field(default="",max_length=2000)
    currency:str=Field(default="IDR",min_length=3,max_length=3)
    price_minor:int=Field(ge=0,le=10_000_000_000)
    duration_days:int=Field(ge=1,le=3650)
    features:list[str]=Field(default_factory=list,max_length=20)
    status:str=Field(default="draft")
    sort_order:int=Field(default=0,ge=0,le=10000)
    @field_validator("slug")
    @classmethod
    def clean_slug(cls,v):
        v=v.strip().lower()
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*",v):raise ValueError("Slug gunakan huruf kecil, angka, dan tanda minus.")
        return v
    @field_validator("currency")
    @classmethod
    def clean_currency(cls,v):
        v=v.upper()
        if v not in {"IDR","USD","SGD","MYR"}:raise ValueError("Currency belum didukung.")
        return v
    @field_validator("status")
    @classmethod
    def valid_status(cls,v):
        if v not in {"draft","active","inactive"}:raise ValueError("Status katalog tidak valid.")
        return v
    @field_validator("features")
    @classmethod
    def clean_features(cls,v):
        cleaned=[str(x).strip()[:180] for x in v if str(x).strip()]
        if len(cleaned)>20:raise ValueError("Maksimal 20 fitur.")
        return cleaned

class OrderInput(BaseModel):
    product_id:str=Field(min_length=36,max_length=36)

@router.get("/api/public/catalog")
def public_catalog(db:Session=Depends(get_db)):
    products=db.scalars(select(CatalogProduct).where(CatalogProduct.status=="active").order_by(CatalogProduct.sort_order,CatalogProduct.created_at)).all()
    return {"data":[public_product(p) for p in products],"meta":{"configured":bool(products)}}

@router.get("/api/admin/catalog")
def admin_catalog(user:AdminUser=Depends(require_admin),db:Session=Depends(get_db)):
    products=db.scalars(select(CatalogProduct).order_by(CatalogProduct.sort_order,CatalogProduct.created_at)).all()
    return {"data":[public_product(p) for p in products]}

@router.post("/api/admin/catalog",status_code=201)
def create_product(payload:ProductInput,request:Request,user:AdminUser=Depends(require_admin),db:Session=Depends(get_db)):
    require_admin_origin(request)
    if db.scalar(select(CatalogProduct).where(CatalogProduct.slug==payload.slug)):raise HTTPException(409,detail={"code":"SLUG_EXISTS","message":"Slug paket sudah digunakan."})
    p=CatalogProduct(id=str(uuid.uuid4()),slug=payload.slug,name=payload.name.strip(),label=payload.label.strip(),description=payload.description.strip(),currency=payload.currency,price_minor=payload.price_minor,duration_days=payload.duration_days,features_json=json.dumps(payload.features,ensure_ascii=False),status=payload.status,sort_order=payload.sort_order,created_at=datetime.now(timezone.utc),updated_at=datetime.now(timezone.utc))
    db.add(p);audit(db,user,"catalog.create","catalog_product",p.id,f"slug={p.slug};status={p.status}");db.commit();db.refresh(p)
    return {"data":public_product(p),"message":"Produk katalog tersimpan."}

@router.put("/api/admin/catalog/{product_id}")
def update_product(product_id:str,payload:ProductInput,request:Request,user:AdminUser=Depends(require_admin),db:Session=Depends(get_db)):
    require_admin_origin(request)
    p=db.get(CatalogProduct,product_id)
    if not p:raise HTTPException(404,detail={"code":"PRODUCT_NOT_FOUND","message":"Produk tidak ditemukan."})
    collision=db.scalar(select(CatalogProduct).where(CatalogProduct.slug==payload.slug,CatalogProduct.id!=product_id))
    if collision:raise HTTPException(409,detail={"code":"SLUG_EXISTS","message":"Slug paket sudah digunakan."})
    for key,value in payload.model_dump().items():
        if key=="features":p.features_json=json.dumps(value,ensure_ascii=False)
        else:setattr(p,key,value)
    p.updated_at=datetime.now(timezone.utc)
    audit(db,user,"catalog.update","catalog_product",p.id,f"slug={p.slug};status={p.status}");db.commit();db.refresh(p)
    return {"data":public_product(p),"message":"Produk katalog diperbarui."}

@router.delete("/api/admin/catalog/{product_id}")
def deactivate_product(product_id:str,request:Request,user:AdminUser=Depends(require_admin),db:Session=Depends(get_db)):
    require_admin_origin(request)
    p=db.get(CatalogProduct,product_id)
    if not p:raise HTTPException(404,detail={"code":"PRODUCT_NOT_FOUND","message":"Produk tidak ditemukan."})
    p.status="inactive";p.updated_at=datetime.now(timezone.utc)
    audit(db,user,"catalog.deactivate","catalog_product",p.id,"Soft-deactivate; product and order history retained.")
    db.commit()
    return {"data":{"id":p.id,"status":p.status},"message":"Produk dinonaktifkan; histori dipertahankan."}

@router.post("/api/member/orders",status_code=201)
def create_order(payload:OrderInput,request:Request,db:Session=Depends(get_db)):
    from app.main import session_member
    member=session_member(request,db)
    if not member or member.status!="active":raise HTTPException(401,detail={"code":"AUTH_REQUIRED","message":"Login member diperlukan."})
    product=db.get(CatalogProduct,payload.product_id)
    if not product or product.status!="active":raise HTTPException(404,detail={"code":"PRODUCT_UNAVAILABLE","message":"Paket tidak tersedia."})
    order=MemberOrder(id=str(uuid.uuid4()),member_id=member.id,product_id=product.id,order_number="PP-"+datetime.now(timezone.utc).strftime("%y%m%d")+"-"+secrets.token_hex(4).upper(),currency=product.currency,amount_minor=product.price_minor,status="pending_payment",created_at=datetime.now(timezone.utc))
    db.add(order);db.commit()
    return {"data":{"id":order.id,"order_number":order.order_number,"product_name":product.name,"currency":order.currency,"amount_minor":order.amount_minor,"price_label":format_price(order.amount_minor,order.currency),"status":order.status,"created_at":order.created_at.isoformat()},"message":"Order dibuat. Belum dibayar; tidak ada akun VPN yang diprovisioning."}

@router.get("/api/member/orders")
def list_member_orders(request:Request,db:Session=Depends(get_db)):
    from app.main import session_member
    member=session_member(request,db)
    if not member or member.status!="active":raise HTTPException(401,detail={"code":"AUTH_REQUIRED","message":"Login member diperlukan."})
    orders=db.scalars(select(MemberOrder).where(MemberOrder.member_id==member.id).order_by(MemberOrder.created_at.desc())).all()
    return {"data":[{"id":o.id,"order_number":o.order_number,"product_id":o.product_id,"currency":o.currency,"amount_minor":o.amount_minor,"price_label":format_price(o.amount_minor,o.currency),"status":o.status,"created_at":o.created_at.isoformat(),"paid_at":o.paid_at.isoformat() if o.paid_at else None} for o in orders]}

@router.get("/api/admin/orders")
def list_admin_orders(user:AdminUser=Depends(require_admin),db:Session=Depends(get_db)):
    orders=db.scalars(select(MemberOrder).order_by(MemberOrder.created_at.desc()).limit(500)).all()
    return {"data":[{"id":o.id,"order_number":o.order_number,"member_id":o.member_id,"product_id":o.product_id,"currency":o.currency,"amount_minor":o.amount_minor,"status":o.status,"created_at":o.created_at.isoformat()} for o in orders]}
