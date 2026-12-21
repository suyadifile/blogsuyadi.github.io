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


def run_one(session_factory: sessionmaker, adapter: VPNProvisioningAdapter | None, max_attempts: int = 5, lease_timeout_seconds: int = 1800) -> dict:
    """Claim/process one job and recover expired processing leases.

    Adapter lookup must reconcile a prior external side effect before retrying
    provision(), because a worker may have died after panel creation.
    """
    if adapter is None:
        return {"status": "adapter_not_configured", "processed": False}

    lease_cutoff = utcnow() - timedelta(seconds=max(1, lease_timeout_seconds))
    with session_factory() as db:
        # A crashed worker leaves status=processing. Expire its lease; jobs that
        # already exhausted attempts are failed closed rather than retried forever.
        db.execute(
            update(ProvisioningJob)
            .where(ProvisioningJob.status == "processing",
                   ProvisioningJob.started_at.is_not(None),
                   ProvisioningJob.started_at < lease_cutoff,
                   ProvisioningJob.attempts < max_attempts)
            .values(status="queued", last_error="worker_lease_expired", updated_at=utcnow())
        )
        db.execute(
            update(ProvisioningJob)
            .where(ProvisioningJob.status == "processing",
                   ProvisioningJob.started_at.is_not(None),
                   ProvisioningJob.started_at < lease_cutoff,
                   ProvisioningJob.attempts >= max_attempts)
            .values(status="failed", last_error="worker_lease_expired_max_attempts", completed_at=utcnow(), updated_at=utcnow())
        )
        db.commit()
        # Claim the oldest queued job in one database-side UPDATE. The status
        # predicate and scalar subquery are evaluated by the database, so two
        # worker processes cannot both claim the same queued row.
        next_job_id = (
            select(ProvisioningJob.id)
            .where(ProvisioningJob.status == "queued")
            .order_by(ProvisioningJob.created_at, ProvisioningJob.id)
            .limit(1)
            .scalar_subquery()
        )
        claimed_id = db.scalar(
            update(ProvisioningJob)
            .where(ProvisioningJob.id == next_job_id, ProvisioningJob.status == "queued")
            .values(status="processing", attempts=ProvisioningJob.attempts + 1, started_at=utcnow(), updated_at=utcnow())
            .returning(ProvisioningJob.id)
        )
        db.commit()
        if not claimed_id:
            return {"status": "queue_empty", "processed": False}
        job_id = claimed_id

    with session_factory() as db:
        job = db.get(ProvisioningJob, job_id)
        order = db.get(MemberOrder, job.order_id) if job else None
        if not job or not order:
            # A claimed job must never remain processing if its order is missing.
            # Treat broken internal references as terminal data-integrity errors;
            # do not send malformed requests to an external panel adapter.
            if job:
                job.status = "failed"
                job.last_error = "job_order_missing"
                job.completed_at = utcnow()
                job.updated_at = utcnow()
                db.commit()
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

    attempt_count = job.attempts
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
        return {"status": "retry_queued" if attempt_count < max_attempts else "failed", "processed": True, "job_id": job_id}
