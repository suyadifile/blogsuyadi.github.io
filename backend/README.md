# PionPerkasa Backend API — starter scaffold

This folder is a development scaffold for a separate VPS API behind the GitHub Pages frontend. It is **not production-ready** and must not be exposed as a customer backend yet.

## Current endpoints
- `GET /health`: service health only.
- `GET /api/public/catalog`: intentionally empty until approved product rules/prices exist.
- `GET /api/auth/session`: always unauthenticated; fail-closed placeholder.
- Login/register/verify/recovery/logout and unknown API routes return HTTP 501. They do not pretend to authenticate or perform transactions.

## Local development
Python 3.11+ recommended for this scaffold.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8765
```

Run tests:
```bash
pip install pytest httpx
pytest -q
```

## Before staging or production
1. Implement persistent database migrations and account/member model; select PostgreSQL for production unless an explicit operational decision favors another DB.
2. Implement password hashing (Argon2id), email verification, rate limits, secure session cookies, session rotation/revocation, CSRF protection, and recovery flow.
3. Configure exact HTTPS frontend origins; don't use wildcard CORS with credentialed cookies.
4. Implement admin auth separately with role checks, MFA/step-up, audit events, and server-side authorization for every action.
5. Payment must be confirmed by signed provider webhook and reconciliation; browser redirects are not proof of payment.
6. VPN account provisioning must use an isolated adapter/job queue, idempotency, safe retries, expiry handling, and audit logs. Do not expose panel/Xray credentials to frontend.
7. Add secrets via VPS environment/secret storage only; never commit `.env`.
8. Deploy to staging, test cookie/CORS/CSRF/session lifecycle, backups and restore, then review before production.

No VPS, live service, payment provider, or VPN panel has been modified or connected by this scaffold.
