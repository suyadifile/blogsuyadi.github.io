"""Database-backed fixed-window API rate limiting shared by backend workers."""
import hashlib
import hmac
import math
import os
from datetime import datetime, timezone

from fastapi import HTTPException, Request
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.models import RateLimitBucket

# Production must provide a stable random secret; fail closed rather than storing raw IPs
# or using an unsalted hash that permits easy reverse lookup.
RATE_LIMIT_HMAC_KEY = os.getenv("RATE_LIMIT_HMAC_KEY", "")


def _client_key(request: Request) -> str:
    # Trust request.client.host only. X-Forwarded-For is intentionally ignored unless
    # a deployment explicitly implements trusted-proxy parsing before this module.
    host = request.client.host if request.client else "unknown"
    if not RATE_LIMIT_HMAC_KEY:
        raise HTTPException(status_code=503, detail={"code": "RATE_LIMIT_CONFIG_MISSING", "message": "Rate limit secret belum dikonfigurasi."})
    return hmac.new(RATE_LIMIT_HMAC_KEY.encode(), host.encode(), hashlib.sha256).hexdigest()


def enforce_rate_limit(request: Request, db: Session, scope: str, limit: int, window_seconds: int):
    now = datetime.now(timezone.utc)
    epoch = int(now.timestamp())
    start = datetime.fromtimestamp(epoch - (epoch % window_seconds), timezone.utc)
    key = _client_key(request)
    values = {"bucket_key": key, "scope": scope, "window_start": start, "count": 1, "updated_at": now}
    dialect = db.get_bind().dialect.name
    if dialect == "sqlite":
        stmt = sqlite_insert(RateLimitBucket).values(**values).on_conflict_do_update(
            index_elements=["bucket_key", "scope", "window_start"],
            set_={"count": RateLimitBucket.count + 1, "updated_at": now})
    elif dialect == "postgresql":
        stmt = pg_insert(RateLimitBucket).values(**values).on_conflict_do_update(
            index_elements=["bucket_key", "scope", "window_start"],
            set_={"count": RateLimitBucket.count + 1, "updated_at": now})
    else:
        raise HTTPException(status_code=503, detail={"code": "RATE_LIMIT_DB_UNSUPPORTED", "message": "Database dialect rate limiter tidak didukung."})
    db.execute(stmt)
    db.flush()
    # Persist attempts even when the endpoint raises 429 or returns an auth error.
    db.commit()
    row = db.get(RateLimitBucket, (key, scope, start))
    count = row.count if row else limit + 1
    if count > limit:
        retry = max(1, int(window_seconds - (epoch % window_seconds)))
        raise HTTPException(status_code=429, detail={"code": "RATE_LIMITED", "message": "Terlalu banyak permintaan. Coba lagi setelah jendela limit berakhir."}, headers={"Retry-After": str(retry)})


def cleanup_rate_limit_buckets(db: Session, older_than_seconds: int = 86400) -> int:
    """Explicit maintenance helper; call from a scheduled job, not on every request."""
    from sqlalchemy import delete
    cutoff = datetime.now(timezone.utc).timestamp() - older_than_seconds
    cutoff_dt = datetime.fromtimestamp(cutoff, timezone.utc)
    result = db.execute(delete(RateLimitBucket).where(RateLimitBucket.updated_at < cutoff_dt))
    return result.rowcount or 0
