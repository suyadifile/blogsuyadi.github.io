# PionPerkasa Backend API — starter scaffold

This folder is a development scaffold for a separate VPS API behind the GitHub Pages frontend. It is **not production-ready** and must not be exposed as a customer backend yet.

## Current endpoints
- `GET /health`: service health only.
- `GET /api/public/catalog`: intentionally empty until product/pricing rules are approved.
- `GET /api/auth/session`: always unauthenticated; fail-closed placeholder.
- Login/register/verify/recovery/logout and unknown API routes return HTTP 501. They do not pretend to authenticate or perform transactions.

## Database and migrations
PostgreSQL is the intended production database. Set `DATABASE_URL` in a private VPS environment file; never commit real credentials. Initial Alembic migration creates `members`, `member_sessions`, and `member_tokens`.

```bash
cp .env.example .env
# Edit .env and replace the sample password with a long random secret.
source .venv/bin/activate
export DATABASE_URL="$(grep '^DATABASE_URL=' .env | cut -d= -f2-)"
alembic upgrade head
alembic current
```

The migration does not create a PostgreSQL role or database. Those must be provisioned separately with least privilege. Review generated SQL and take a backup before applying migrations to any database with existing data.

## Authentication environment\n\n- Configure `ADMIN_EMAIL` and `ADMIN_PASSWORD_HASH` on the backend only. Generate a hash locally after installing dependencies: `python -c 'from getpass import getpass; from argon2 import PasswordHasher; print(PasswordHasher().hash(getpass()))'`. Never put the raw admin password or hash in GitHub issues, frontend files, or chat.\n- Configure SMTP host/user/password/from values in the private `.env` to send email verification and password recovery. Registration fails closed if SMTP is not configured; recovery intentionally returns a generic accepted response to avoid account enumeration.\n- The initial login throttle is process-local (10 attempts per IP/email in a 15-minute window). It is not distributed across workers or restarts; production must add durable/shared rate limiting before public exposure.\n- Cookies use `Secure` and `SameSite=None` for the separate HTTPS frontend/API origin. Do not test real auth over plain HTTP. CSRF token is returned by session endpoint and kept in frontend memory for POST requests.\n\n## Local development
Python 3.11+ recommended.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8765
```

Run tests:
```bash
pip install pytest httpx
PYTHONPATH=. pytest -q
```

## Before staging or production
1. Run migrations against a dedicated staging database and verify backup/restore.
2. Add durable distributed login throttling/temporary lockout, password-reset UI, abuse monitoring, and operational email delivery tests; auth routes currently rely on basic request validation and do not yet include durable rate limiting.
3. Configure exact HTTPS frontend origins; don't use wildcard CORS with credentialed cookies.
4. Admin auth uses standard password login without MFA; complete admin account provisioning, role checks, durable rate limits, audit events, and server-side authorization for every action.
5. Payment must be confirmed by signed provider webhook and reconciliation; browser redirects are not proof of payment.
6. VPN account provisioning must use an isolated adapter/job queue, idempotency, safe retries, expiry handling, and audit logs. Do not expose panel/Xray credentials to frontend.
7. Add secrets via VPS environment/secret storage only; never commit `.env`.
8. Deploy to staging, test cookie/CORS/CSRF/session lifecycle, backups and restore, then review before production.

No VPS, live service, payment provider, or VPN panel has been modified or connected by this scaffold.
