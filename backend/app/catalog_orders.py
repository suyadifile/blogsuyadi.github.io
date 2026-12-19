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
    raw=request.cookies.get("pp_member_session")
    if not raw:return None
    import hashlib
    row=db.scalar(select(MemberSession).where(MemberSession.token_hash==hashlib.sha256(raw.encode()).hexdigest()))
    if not row or row.revoked_at:return None
    expiry=row.expires_at.replace(tzinfo=timezone.utc) if row.expires_at.tzinfo is None else row.expires_at
    if expiry<=datetime.now(timezone.utc):return None
    return db.get(Member,row.member_id)


