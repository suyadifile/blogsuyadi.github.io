"""Single-job provisioning worker core.

This module is deliberately not started by the API process. Deploy/run it as a
separate worker only after a verified panel adapter is configured.
"""
from __future__ import annotations

from datetime import timedelta
from uuid import uuid4

from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from .models import MemberOrder, ProvisioningJob, utcnow
from .provisioning_adapter import ProvisioningRequest, VPNProvisioningAdapter


def run_one(session_factory: sessionmaker, adapter: VPNProvisioningAdapter | None, max_attempts: int = 5) -> dict:
    """Claim and process one job. No adapter means a safe no-op, leaving jobs queued."""
    if adapter is None:
        return {"status": "adapter_not_configured", "processed": False}

    with session_factory() as db:
        job = db.scalar(select(ProvisioningJob).where(ProvisioningJob.status == "queued").order_by(ProvisioningJob.created_at).limit(1))
        if not job:
            return {"status": "queue_empty", "processed": False}
        claimed = db.execute(
            update(ProvisioningJob)
            .where(ProvisioningJob.id == job.id, ProvisioningJob.status == "queued")
            .values(status="processing", attempts=ProvisioningJob.attempts + 1, started_at=utcnow(), updated_at=utcnow())
        )
        if claimed.rowcount != 1:
            db.rollback()
            return {"status": "claim_lost", "processed": False}
        db.commit()
        job_id = job.id

    with session_factory() as db:
        job = db.get(ProvisioningJob, job_id)
        order = db.get(MemberOrder, job.order_id) if job else None
        if not job or not order:
            return {"status": "job_or_order_missing", "processed": False}
        request = ProvisioningRequest(
            job_id=job.id,
            order_id=order.id,
            member_id=order.member_id,
            package_name=order.package_name_snapshot,
            package_price=order.price_amount_snapshot,
            currency=order.currency_snapshot,
            order_type=order.order_type,
        )

    try:
        # A timeout may mean the panel already created the account. Reconcile first.
        result = adapter.lookup(request.job_id)
        if result is None:
            result = adapter.provision(request)
        with session_factory() as db:
            job = db.get(ProvisioningJob, job_id)
            if job and job.status == "processing":
                job.status = "succeeded"
                job.external_account_id = result.external_account_id[:160]
                job.provisioned_expires_at = result.expires_at
                job.last_error = None
                job.completed_at = utcnow()
                job.updated_at = utcnow()
                db.commit()
        return {"status": "succeeded", "processed": True, "job_id": job_id}
    except Exception as exc:
        # Do not persist exception text: it may contain panel URLs, credentials or PII.
        with session_factory() as db:
            job = db.get(ProvisioningJob, job_id)
            if job and job.status == "processing":
                job.status = "queued" if job.attempts < max_attempts else "failed"
                job.last_error = f"adapter_error:{type(exc).__name__}"[:500]
                job.updated_at = utcnow()
                db.commit()
        return {"status": "retry_queued" if job and job.attempts < max_attempts else "failed", "processed": True, "job_id": job_id}
