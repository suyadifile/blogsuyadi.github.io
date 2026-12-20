# PionPerkasa Backend API

Backend service for the separate API VPS behind the GitHub Pages frontend. **Not production-ready; do not expose as a live customer backend yet.**

## Implemented endpoints

- `GET /health`: health only.
- `GET /api/public/catalog`: active package catalog populated through admin CRUD; starts empty until owner enters approved products/prices.
- Admin package catalog create/update and audit; member order request/history with snapshot price and admin review; member wallet payment for `awaiting_payment` orders with balance validation and unique-ledger idempotency. Wallet-paid orders become `paid`; this is **not** proof of VPN account provisioning.
- Member registration, email verification, Argon2id password login, backend-managed session, logout, recovery request and password-reset token route.
- Admin login/session/logout with standard email/password and Argon2id hash configured in environment. **Admin MFA/OTP/WebAuthn is intentionally not required.**
- Manual QRIS top-up submissions are reviewed by admin; wallet is credited only after approval. Wallet payment endpoint: `POST /api/member/orders/{order_id}/wallet-pay`. Paid orders are not automatically provisioned; no Xray/VPN adapter or provisioning worker is connected yet.

## Database and migrations

PostgreSQL is intended for staging/production. Set `DATABASE_URL` in a private host environment; never commit credentials. Local development defaults to SQLite. Alembic migrations create members, member sessions, member tokens, admin sessions, system settings, audit events, catalog packages, member orders, and persistent login throttles.

```bash
cp .env.example .env
# Set DATABASE_URL and private auth/SMTP settings in .env
source .venv/bin/activate
alembic upgrade head
alembic current
```

The migration does not create a PostgreSQL role or database. Provision them separately with least privilege. Review migration SQL and take a backup before applying to any existing database.

## Authentication environment

- Set `ADMIN_EMAIL` and `ADMIN_PASSWORD_HASH` on the backend only. Generate a hash locally after installing dependencies:
  `python -c 'from getpass import getpass; from argon2 import PasswordHasher; print(PasswordHasher().hash(getpass()))'`
  Never put the raw admin password/hash in frontend files, GitHub issues, or chat.
- Set SMTP host/user/password/from in private `.env` for verification and recovery mail. Registration fails closed if SMTP is not configured. Recovery returns a generic accepted response to prevent account enumeration.
- Password minimum is 12 characters; passwords are hashed with Argon2id. Verification/reset tokens are random and only their SHA-256 digests are stored; they expire and are single-use.
- Session tokens are random, server-side hashed, expiring and revocable. Cookies use `HttpOnly`, `Secure`, `SameSite=None` for the cross-origin HTTPS frontend/API. CSRF token is returned from session endpoint and kept in frontend memory for POST requests.
- Login throttling is persisted in the database: 10 attempts per hashed IP/email key in a 15-minute window trigger a 15-minute block. It is shared across workers using the same DB. Add monitoring, stronger abuse controls, and concurrency/load testing before public exposure.
- Admin auth currently uses one configured admin identity from environment; role hierarchy and admin resource APIs are still limited. Admin system settings are persisted, secrets are encrypted with Fernet under `SETTINGS_ENCRYPTION_KEY`, secret values are write-only/masked, and setting changes create audit events. Cloudflare/SSL fields only save configuration; they do not automatically alter DNS or certificates.

## Local development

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

Generate a Fernet key with `python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'` and store it privately as `SETTINGS_ENCRYPTION_KEY`. Back it up securely; losing it makes encrypted payment/Cloudflare secrets unrecoverable.

For an isolated staging deployment using Docker Compose, see the repository root `DEPLOYMENT_STAGING.md`. Alembic automatically reads `backend/.env` through dotenv when run locally.

## Before staging or production

1. Run migrations against a dedicated staging database and verify backup/restore.
2. Load/concurrency test persistent throttling, add abuse monitoring, and run SMTP delivery tests with actual staging email.
3. Configure exact HTTPS frontend origins; never use wildcard CORS with credentialed cookies.
4. Complete admin provisioning, role hierarchy, admin mutation audit and login/security audit. Admin login remains standard password-only; no MFA.
5. Confirm approved catalog terms/prices and add idempotent order lifecycle, wallet and billing rules.
6. Manual QRIS top-ups are credited only after admin checks the transfer against bank/e-wallet records. Automated gateway payments require provider-signed webhook, replay protection and reconciliation; browser redirects are not proof of payment.
7. VPN provisioning must use an isolated adapter/job queue, idempotency, safe retries, expiry handling and audit logs. The wallet endpoint currently stops at `paid`; implement an atomic provisioning outbox/job record and worker before calling any VPN panel. Keep credentials server-side; never expose panel credentials to frontend. A real adapter needs documented panel/API details, test endpoint and explicitly scoped staging credentials.
8. Implement actual Cloudflare SSL/DNS actions, cache cleanup and plugin registry/adapter lifecycle only with appropriate secret scope and review.
9. Keep secrets in VPS environment/secret storage; never commit `.env`.
10. Deploy to staging, test cookie/CORS/CSRF/session lifecycle, backups/restore, and review before production.

No VPS, live service, payment provider, or VPN panel has been modified or connected by this repository work.


## Provisioning queue foundation

Paid wallet orders now atomically create one durable `provisioning_jobs` row
(`queued`) in the same database transaction as the wallet debit and order
status update. The unique order constraint prevents duplicate queue rows.
Provider webhook settlement also enqueues a job when it marks an order paid.
Members can read their own job state at
`GET /api/member/orders/{order_id}/provisioning`; admins can inspect the
read-only queue at `GET /api/admin/provisioning/jobs`.

This is queue persistence and API visibility, not VPN account creation.
`app/provisioning_adapter.py` defines the contract for a future panel adapter.
No panel API or credentials are configured and no account is provisioned by the
API process. Jobs remain queued until a verified adapter and separately run
worker are configured.


## Worker execution boundary

`app/provisioning_worker.py` provides a callable single-job worker core. It
recovers expired `processing` leases (requeueing below the retry limit and
failing exhausted jobs), claims the oldest queued job with a database-side
atomic update and `RETURNING`, increments attempts, and reconciles via adapter
lookup before attempting create. On success it stores a bounded external
account reference and expiry value; adapter failures are requeued up to the
retry limit. Error persistence stores only exception type, not raw exception
messages, to avoid leaking panel credentials or personal data.

The worker is not started by FastAPI and is not a production daemon yet. Calling
it without an adapter is a safe no-op that leaves the job queued. The database
claim is designed to prevent duplicate claims, but multi-process concurrency
and crash-window behavior still need dedicated integration/load testing. A
production deployment still requires a verified, idempotent panel adapter,
scheduler/service supervision, operational monitoring, and integration/E2E
tests against an isolated test panel.
