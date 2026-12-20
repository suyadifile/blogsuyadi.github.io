# PionPerkasa VPN — Public Website, Member Portal, Admin Panel & API

This repository contains a responsive public site and frontend member/admin portal, plus a FastAPI backend with initial authentication, catalog, order-request, settings and audit modules.

**Status: early staging implementation, not production-ready.** The UI and selected API modules are functional in tests, but payment settlement, VPN provisioning, customer account lifecycle, live SMTP delivery, staging deployment and full security review are still outstanding.

## Repository

- `index.html`: responsive branded landing page, backend-fed public catalog, safe public copy/announcement settings
- `member.html`: registration/login/recovery, member profile and order-request/history UI; account/wallet/transaction areas remain unconnected
- `admin-login.html`: standard admin email/password login (no MFA)
- `admin.html`: dashboard/member list, catalog CRUD, order review, system settings, plugin/integration overview and audit UI
- `assets/`: frontend API adapter, session UI, member/admin flows, settings/catalog controllers
- `backend/app/`: FastAPI auth/session, member profile/order, admin dashboard/catalog/order/settings/audit APIs
- `backend/migrations/`: five Alembic migrations
- `backend/tests/`: integration tests for auth lifecycle, CSRF, session revocation, admin settings/secret masking, catalog and order flow
- `docker-compose.yml`, `backend/Dockerfile`: separate API/PostgreSQL staging setup
- `DEPLOYMENT_STAGING.md`: safe staging deployment guide
- `PROJECT_STATUS.md`: verified status, remaining blockers and acceptance roadmap

## Implemented backend behavior

- Member registration with email verification, Argon2id password hashing, one-time hashed tokens, secure backend session, logout/revocation and password recovery/reset.
- CSRF validation for cookie-authenticated mutations and login; secure HttpOnly/Secure/SameSite cookies.
- Database-backed login throttling: 10 attempts per hashed IP/email key in a 15-minute window, then 15-minute block.
- Admin login/session/logout uses one environment-configured email and Argon2id password hash. Admin MFA/OTP/WebAuthn is intentionally out of scope.
- Admin dashboard/member list, package catalog create/update, public active catalog, member order request/history, admin order review status, persisted public/admin settings and settings audit.
- Payment API/webhook secrets and Cloudflare API token are encrypted with Fernet; secret values are write-only/masked in API responses.
- No payment is marked paid by a browser redirect or admin status edit. No VPN credential is provisioned by this backend yet.

## Preview vs staging

The public frontend API origin in `assets/config.js` is intentionally blank. Pages stay in preview mode until an approved HTTPS API host is configured. The frontend config is public and must never contain credentials.

The backend uses SQLite for local development by default; PostgreSQL is intended for staging/production. SMTP, admin password hash, encryption key, DB password and provider credentials belong only in private backend environment/secret storage.

## Local backend development

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Set private SMTP, ADMIN_EMAIL, ADMIN_PASSWORD_HASH, SETTINGS_ENCRYPTION_KEY and DATABASE_URL.
alembic upgrade head
PYTHONPATH=. pytest -q
uvicorn app.main:app --host 127.0.0.1 --port 8765
```

Generate the admin Argon2id hash locally:

```bash
python -c 'from getpass import getpass; from argon2 import PasswordHasher; print(PasswordHasher().hash(getpass()))'
```

Generate the Fernet secret-store key:

```bash
python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'
```

Never commit `.env`, raw passwords, payment keys, Cloudflare tokens, VPN panel credentials or private keys.

## Staging

Use a separate API VPS—not an existing live VPN/Xray host. See [DEPLOYMENT_STAGING.md](DEPLOYMENT_STAGING.md). Compose binds API to localhost and keeps PostgreSQL private; terminate HTTPS at a trusted reverse proxy. Do not deploy, migrate a live database, restart services, or connect payment/VPN systems without explicit approval and a staging rehearsal.

## Release blockers

- Owner-approved service terms, support channel, package details/pricing and operating policies.
- SMTP production delivery test and expired/reused token, concurrency and abuse/load tests.
- Admin account provisioning/roles and full security/audit coverage.
- Payment gateway adapter, signed webhook validation, replay protection, reconciliation, wallet/deposit and refund lifecycle.
- VPN panel/node adapter, asynchronous provisioning worker, idempotent create/update/delete, account expiry and retry handling.
- Cache cleanup and actual plugin registry/adapter lifecycle; Cloudflare settings currently save configuration only and do not change DNS/SSL automatically.
- Staging browser E2E, backup/restore rehearsal, TLS/CORS/session review and production security review.

See [PROJECT_STATUS.md](PROJECT_STATUS.md) for the detailed acceptance criteria. No live VPS, Xray, Nginx, customer accounts or payment provider has been modified by repository work.
