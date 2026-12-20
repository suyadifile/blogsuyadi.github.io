"""Manual QRIS top-up submissions and admin-reviewed wallet crediting."""
from __future__ import annotations
import os, json
from datetime import datetime, timezone
from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from .database import get_db
from .models import QRISTopUp, WalletLedger, AuditEvent
from .auth import require_member, require_admin, require_csrf, now

router=APIRouter()

class TopUpInput(BaseModel):
    amount: int = Field(ge=10000, le=10000000)
    payer_name: str = Field(min_length=2,max_length=120)
    reference_note: str = Field(min_length=2,max_length=160)
    proof_url: str | None = Field(default=None,max_length=1000)

class ReviewInput(BaseModel):
    status: str = Field(pattern="^(approved|rejected)$")
    admin_note: str = Field(default="",max_length=500)

def public_topup_settings():
    return {"qris_image_url":os.getenv("QRIS_IMAGE_URL",""),"qris_owner":os.getenv("QRIS_OWNER_NAME","PionPerkasa VPN"),"minimum_amount":10000,"currency":"IDR","manual_review":True}

@router.get("/api/public/payment-info")
def payment_info():
    return {"data":public_topup_settings()}

@router.post("/api/member/topups")
def submit_topup(data:TopUpInput,request:Request,db:Session=Depends(get_db)):
    require_csrf(request); member=require_member(db,request)
    row=QRISTopUp(id=str(uuid4()),member_id=member.id,amount=data.amount,payer_name=data.payer_name.strip(),reference_note=data.reference_note.strip(),proof_url=data.proof_url,status="pending",admin_note="",reviewed_by=None,created_at=now(),reviewed_at=None)
    db.add(row); db.commit()
    return {"data":{"id":row.id,"amount":row.amount,"status":row.status,"message":"Konfirmasi top-up diterima. Saldo menunggu pemeriksaan admin."}}

@router.get("/api/member/topups")
def list_topups(request:Request,db:Session=Depends(get_db)):
    member=require_member(db,request)
    rows=db.scalars(select(QRISTopUp).where(QRISTopUp.member_id==member.id).order_by(QRISTopUp.created_at.desc()).limit(100)).all()
    return {"data":[{"id":r.id,"amount":r.amount,"payer_name":r.payer_name,"reference_note":r.reference_note,"proof_url":r.proof_url,"status":r.status,"admin_note":r.admin_note,"created_at":r.created_at.isoformat(),"reviewed_at":r.reviewed_at.isoformat() if r.reviewed_at else None} for r in rows]}

@router.get("/api/admin/topups")
def admin_topups(request:Request,db:Session=Depends(get_db)):
    require_admin(db,request)
    rows=db.scalars(select(QRISTopUp).order_by(QRISTopUp.created_at.desc()).limit(250)).all()
    return {"data":[{"id":r.id,"member_id":r.member_id,"amount":r.amount,"payer_name":r.payer_name,"reference_note":r.reference_note,"proof_url":r.proof_url,"status":r.status,"admin_note":r.admin_note,"created_at":r.created_at.isoformat()} for r in rows]}

@router.post("/api/admin/topups/{topup_id}/review")
def review_topup(topup_id:str,data:ReviewInput,request:Request,db:Session=Depends(get_db)):
    require_csrf(request); admin=require_admin(db,request); row=db.get(QRISTopUp,topup_id)
    if not row: raise HTTPException(404,detail={"code":"TOPUP_NOT_FOUND","message":"Konfirmasi top-up tidak ditemukan."})
    if row.status!="pending": raise HTTPException(409,detail={"code":"TOPUP_ALREADY_REVIEWED","message":"Top-up sudah diproses; tidak bisa dikreditkan ulang."})
    row.status=data.status; row.admin_note=data.admin_note.strip(); row.reviewed_by=admin.email if hasattr(admin,"email") else str(admin.id); row.reviewed_at=now()
    if data.status=="approved":
        db.add(WalletLedger(id=str(uuid4()),member_id=row.member_id,amount_delta=row.amount,currency="IDR",kind="qris_topup_credit",reference=row.id,created_at=now()))
    db.add(AuditEvent(id=str(uuid4()),actor=row.reviewed_by,action="qris_topup_"+data.status,target=row.id,details=json.dumps({"amount":row.amount,"member_id":row.member_id,"note":row.admin_note}),created_at=now()))
    db.commit()
    return {"data":{"id":row.id,"status":row.status,"credited_amount":row.amount if row.status=="approved" else 0,"message":"Top-up disetujui dan saldo dikreditkan." if row.status=="approved" else "Top-up ditolak."}}

@router.get("/api/member/wallet")
def wallet(request:Request,db:Session=Depends(get_db)):
    member=require_member(db,request)
    rows=db.scalars(select(WalletLedger).where(WalletLedger.member_id==member.id).order_by(WalletLedger.created_at.desc()).limit(100)).all()
    all_rows=db.scalars(select(WalletLedger).where(WalletLedger.member_id==member.id)).all()
    balance=sum(r.amount_delta for r in all_rows)
    return {"data":{"balance":balance,"currency":"IDR","entries":[{"id":r.id,"amount_delta":r.amount_delta,"currency":r.currency,"kind":r.kind,"reference":r.reference,"created_at":r.created_at.isoformat()} for r in rows]}}
