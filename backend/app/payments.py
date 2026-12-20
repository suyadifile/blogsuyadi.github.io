"""Payment intents and append-only wallet ledger; provider settlement is webhook-only."""
from __future__ import annotations
import hashlib, hmac, json, os
from datetime import timedelta
from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from .database import get_db
from .models import Member, MemberOrder, PaymentIntent, PaymentEvent, WalletLedger, ProvisioningJob
from .auth import require_member, require_csrf, require_admin, now

router = APIRouter()

class PaymentCreate(BaseModel):
    order_id: str = Field(min_length=36, max_length=36)
    provider: str = Field(min_length=2, max_length=32)

@router.post("/api/member/payments")
def create_payment(data: PaymentCreate, request: Request, db: Session=Depends(get_db)):
    require_csrf(request); member=require_member(db,request)
    order=db.get(MemberOrder,data.order_id)
    if not order or order.member_id != member.id:
        raise HTTPException(404,detail={"code":"ORDER_NOT_FOUND","message":"Order tidak ditemukan."})
    if order.status not in ("pending_review","awaiting_payment"):
        raise HTTPException(409,detail={"code":"ORDER_NOT_PAYABLE","message":"Order tidak dalam status pembayaran."})
    if data.provider not in ("midtrans","xendit","manual"):
        raise HTTPException(422,detail={"code":"PAYMENT_PROVIDER_UNSUPPORTED","message":"Provider belum didukung."})
    existing=db.scalar(select(PaymentIntent).where(PaymentIntent.order_id==order.id,PaymentIntent.status=="pending"))
    if existing:
        return {"data":{"payment_id":existing.id,"status":existing.status,"amount":existing.amount,"currency":existing.currency,"provider":existing.provider,"checkout_url":existing.checkout_url,"provider_ready":False}}
    intent=PaymentIntent(id=str(uuid4()),order_id=order.id,member_id=member.id,provider=data.provider,provider_reference=None,amount=order.price_amount_snapshot,currency=order.currency_snapshot,status="pending",checkout_url=None,expires_at=now()+timedelta(minutes=30),created_at=now(),paid_at=None)
    db.add(intent); db.commit()
    return {"data":{"payment_id":intent.id,"status":"pending","amount":intent.amount,"currency":intent.currency,"provider":intent.provider,"checkout_url":None,"provider_ready":False}}


@router.post("/api/member/orders/{order_id}/wallet-pay")
def pay_order_with_wallet(order_id: str, request: Request, db: Session=Depends(get_db)):
    """Debit wallet once; VPN provisioning remains a separate, unintegrated step."""
    require_csrf(request)
    member=require_member(db,request)
    db.scalar(select(Member).where(Member.id==member.id).with_for_update())
    order=db.get(MemberOrder,order_id)
    if not order or order.member_id!=member.id:
        raise HTTPException(404,detail={"code":"ORDER_NOT_FOUND","message":"Order tidak ditemukan."})
    kind="order_wallet_debit"
    existing=db.scalar(select(WalletLedger).where(WalletLedger.kind==kind,WalletLedger.reference==order.id))
    if existing:
        return {"data":{"order_id":order.id,"status":order.status,"paid":True,"duplicate":True,"provisioning_status":"queued","provisioning_job_id":(db.scalar(select(ProvisioningJob).where(ProvisioningJob.order_id==order.id)).id if db.scalar(select(ProvisioningJob).where(ProvisioningJob.order_id==order.id)) else None),"message":"Order sudah dibayar dan masuk antrean provisioning. Worker/panel VPN belum terhubung; akun belum dibuat."}}
    if order.status!="awaiting_payment":
        raise HTTPException(409,detail={"code":"ORDER_NOT_PAYABLE","message":"Order harus berstatus awaiting_payment setelah review admin."})
    entries=db.scalars(select(WalletLedger).where(WalletLedger.member_id==member.id)).all()
    balance=sum(row.amount_delta for row in entries)
    if order.price_amount_snapshot<=0:
        raise HTTPException(409,detail={"code":"INVALID_ORDER_AMOUNT","message":"Nominal order tidak valid."})
    if balance<order.price_amount_snapshot:
        raise HTTPException(409,detail={"code":"WALLET_INSUFFICIENT_FUNDS","message":"Saldo wallet tidak cukup.","balance":balance,"required":order.price_amount_snapshot})
    job=ProvisioningJob(id=str(uuid4()),order_id=order.id,status="queued",attempts=0,created_at=now(),updated_at=now())\n    db.add(job)\n    db.add(WalletLedger(id=str(uuid4()),member_id=member.id,amount_delta=-order.price_amount_snapshot,currency=order.currency_snapshot,kind=kind,reference=order.id,created_at=now()))
    order.status="paid"; order.updated_at=now()
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        winner=db.scalar(select(WalletLedger).where(WalletLedger.kind==kind,WalletLedger.reference==order.id))
        if winner:
            refreshed=db.get(MemberOrder,order.id)
            return {"data":{"order_id":order.id,"status":refreshed.status,"paid":True,"duplicate":True,"provisioning_status":"queued","provisioning_job_id":(db.scalar(select(ProvisioningJob).where(ProvisioningJob.order_id==order.id)).id if db.scalar(select(ProvisioningJob).where(ProvisioningJob.order_id==order.id)) else None),"message":"Order sudah dibayar dan masuk antrean provisioning. Worker/panel VPN belum terhubung; akun belum dibuat."}}
        raise
    return {"data":{"order_id":order.id,"status":"paid","paid":True,"duplicate":False,"provisioning_status":"queued","provisioning_job_id":job.id,"message":"Pembayaran wallet berhasil dan job masuk antrean. Worker/panel VPN belum terhubung; akun belum dibuat."}}


@router.get("/api/member/orders/{order_id}/provisioning")
def member_order_provisioning(order_id: str, request: Request, db: Session=Depends(get_db)):
    """Return only the provisioning state for the signed-in member's own order."""
    member=require_member(db,request)
    order=db.get(MemberOrder,order_id)
    if not order or order.member_id != member.id:
        raise HTTPException(404,detail={"code":"ORDER_NOT_FOUND","message":"Order tidak ditemukan."})
    job=db.scalar(select(ProvisioningJob).where(ProvisioningJob.order_id==order.id))
    if not job:
        return {"data":{"order_id":order.id,"status":"not_queued","message":"Belum ada job provisioning untuk order ini."}}
    return {"data":{"order_id":order.id,"job_id":job.id,"status":job.status,"attempts":job.attempts,"last_error":job.last_error,"created_at":job.created_at.isoformat(),"updated_at":job.updated_at.isoformat(),"completed_at":job.completed_at.isoformat() if job.completed_at else None,"external_account_id":job.external_account_id,"provisioned_expires_at":job.provisioned_expires_at}}

@router.get("/api/admin/provisioning/jobs")
def admin_provisioning_jobs(request: Request, db: Session=Depends(get_db)):
    """Protected read-only queue view; no manual success/failure controls."""
    require_admin(db,request)
    rows=db.scalars(select(ProvisioningJob).order_by(ProvisioningJob.created_at.desc()).limit(200)).all()
    return {"data":[{"id":j.id,"order_id":j.order_id,"status":j.status,"attempts":j.attempts,"last_error":j.last_error,"created_at":j.created_at.isoformat(),"updated_at":j.updated_at.isoformat(),"completed_at":j.completed_at.isoformat() if j.completed_at else None} for j in rows]}

@router.get("/api/member/payments")
def list_payments(request: Request, db: Session=Depends(get_db)):
    member=require_member(db,request)
    rows=db.scalars(select(PaymentIntent).where(PaymentIntent.member_id==member.id).order_by(PaymentIntent.created_at.desc()).limit(100)).all()
    return {"data":[{"id":p.id,"order_id":p.order_id,"amount":p.amount,"currency":p.currency,"provider":p.provider,"status":p.status,"created_at":p.created_at.isoformat(),"paid_at":p.paid_at.isoformat() if p.paid_at else None} for p in rows]}

@router.get("/api/member/wallet")
def wallet(request: Request, db: Session=Depends(get_db)):
    member=require_member(db,request)
    rows=db.scalars(select(WalletLedger).where(WalletLedger.member_id==member.id).order_by(WalletLedger.created_at.desc()).limit(100)).all()
    balance=sum(r.amount_delta for r in db.scalars(select(WalletLedger).where(WalletLedger.member_id==member.id)).all())
    return {"data":{"balance":balance,"currency":"IDR","entries":[{"id":r.id,"amount_delta":r.amount_delta,"currency":r.currency,"kind":r.kind,"reference":r.reference,"created_at":r.created_at.isoformat()} for r in rows]}}

@router.post("/api/webhooks/{provider}")
async def payment_webhook(provider: str, request: Request, db: Session=Depends(get_db)):
    raw=await request.body(); signature=request.headers.get("x-pp-signature","")
    secret=os.getenv(f"PAYMENT_{provider.upper()}_WEBHOOK_SECRET","")
    if not secret: raise HTTPException(503,detail={"code":"WEBHOOK_NOT_CONFIGURED","message":"Webhook provider belum dikonfigurasi."})
    expected=hmac.new(secret.encode(),raw,hashlib.sha256).hexdigest()
    if not signature or not hmac.compare_digest(signature,expected): raise HTTPException(401,detail={"code":"WEBHOOK_SIGNATURE_INVALID","message":"Signature webhook tidak valid."})
    try: payload=json.loads(raw)
    except Exception: raise HTTPException(400,detail={"code":"WEBHOOK_INVALID_JSON","message":"Payload JSON tidak valid."})
    event_id=str(payload.get("event_id",""))[:160]; payment_id=str(payload.get("payment_id","")); status=str(payload.get("status",""))
    if not event_id or not payment_id: raise HTTPException(422,detail={"code":"WEBHOOK_FIELDS_REQUIRED","message":"event_id dan payment_id diperlukan."})
    if db.scalar(select(PaymentEvent).where(PaymentEvent.provider==provider,PaymentEvent.event_id==event_id)): return {"data":{"accepted":True,"duplicate":True}}
    intent=db.get(PaymentIntent,payment_id)
    if not intent or intent.provider!=provider: raise HTTPException(404,detail={"code":"PAYMENT_NOT_FOUND","message":"Payment tidak ditemukan."})
    db.add(PaymentEvent(id=str(uuid4()),provider=provider,event_id=event_id,payment_intent_id=intent.id,payload_digest=hashlib.sha256(raw).hexdigest(),received_at=now()))
    if status=="paid":
        if int(payload.get("amount",-1))!=intent.amount or payload.get("currency")!=intent.currency:
            db.rollback(); raise HTTPException(409,detail={"code":"PAYMENT_AMOUNT_MISMATCH","message":"Jumlah atau mata uang tidak cocok."})
        if intent.status!="paid":
            intent.status="paid"; intent.paid_at=now(); order=db.get(MemberOrder,intent.order_id); order.status="paid"
            db.add(WalletLedger(id=str(uuid4()),member_id=intent.member_id,amount_delta=intent.amount,currency=intent.currency,kind="payment_credit",reference=intent.id,created_at=now()))
    elif status in ("failed","expired","cancelled") and intent.status=="pending": intent.status=status
    try:
        db.commit()
    except IntegrityError:
        # The provider/event unique index is the final arbiter when identical
        # webhooks race. The losing transaction must roll back before checking
        # the winner; otherwise it can surface as a 500 instead of idempotency.
        db.rollback()
        duplicate=db.scalar(select(PaymentEvent).where(PaymentEvent.provider==provider,PaymentEvent.event_id==event_id))
        if duplicate:
            return {"data":{"accepted":True,"duplicate":True}}
        raise
    return {"data":{"accepted":True,"duplicate":False,"payment_status":intent.status}}

@router.get("/api/admin/payments")
def admin_payments(request: Request, db: Session=Depends(get_db)):
    require_admin(db,request)
    rows=db.scalars(select(PaymentIntent).order_by(PaymentIntent.created_at.desc()).limit(200)).all()
    return {"data":[{"id":p.id,"order_id":p.order_id,"member_id":p.member_id,"provider":p.provider,"amount":p.amount,"currency":p.currency,"status":p.status,"created_at":p.created_at.isoformat(),"paid_at":p.paid_at.isoformat() if p.paid_at else None} for p in rows]}
