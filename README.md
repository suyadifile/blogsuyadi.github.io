# PionPerkasa VPN — Website & Service Platform

Repository for the PionPerkasa VPN public website and member/admin frontend, with a separate FastAPI + PostgreSQL backend in `backend/`.

## Project status
This branch is an active build and is **not production-ready**. GitHub Pages currently serves the static frontend. The backend API origin is intentionally blank in `assets/config.js`, so the frontend does not send requests until the HTTPS API domain is configured. UI preview is not live service functionality.

## Frontend
- `index.html`: public marketing page and backend-driven catalog (does not invent package names or prices).
- `member.html`: member portal, login/register/recovery forms, gated private-data views.
- `verify-email.html`: submits email verification token to `POST /api/auth/verify-email`.
- `reset-password.html`: submits one-use reset token and new password to `POST /api/auth/reset-password`.
- `admin.html` and `admin-login.html`: existing admin UI/login scaffolding. Admin authentication and protected admin APIs are not implemented yet; these pages are preview-only.
- `assets/config.js`: set only the public HTTPS API base URL after the API domain, TLS, CORS, cookie settings, and deployment have been validated. Never place SMTP, payment gateway, Cloudflare, or signing secrets here.

## Backend implemented
- FastAPI health endpoint and fail-closed placeholder for unknown API routes.
- PostgreSQL/SQLAlchemy models and initial Alembic migration for member, session, and one-use token tables.
- Member registration with email normalization, validation, Argon2 password hashing, and pending-verification state.
- One-use, hashed 24-hour email verification token.
- Verified-member login with random opaque HttpOnly/Secure/SameSite cookie; database stores token digest.
- Session check/logout and authenticated member profile.
- Generic forgot-password response; one-use hashed 30-minute reset token; reset changes Argon2 hash and revokes member sessions.
- CORS origin allowlist and mutation Origin checks.

## Not implemented or not validated
- Admin identity bootstrap, role authorization, MFA/step-up, admin session, and append-only audit.
- Admin Panel SMTP settings and test-send workflow. SMTP is currently read from private backend environment configuration; user plans to configure and test it from Admin Panel once that protected feature exists.
- Rate limits, CSRF token enforcement, mail throttling, security review, and provider delivery validation.
- API HTTPS domain, reverse proxy, production frontend API configuration, and browser E2E.
- Member UI resend-verification flow, full password/security management, catalog/orders/wallet/deposits.
- Admin CRUD for catalog, branding, announcements, payment provider settings, SSL/Cloudflare controls, cache tools, members, nodes, jobs, and audit.
- Payment gateway integration, signed webhook/idempotency/reconciliation.
- VPN provisioning adapter/job queue, retry safety, exact expiry handling, and integration to the existing New-Main node agent/control plane.
- Deployment hardening, restricted service user, backup/restore verification, and load/abuse tests.

## Test locally
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt pytest httpx
PYTHONPATH=. pytest -q
```

Tests exist but must be run and reviewed against the current branch before claiming they pass. CI status is not assumed.

## Deployment safety
- Do not merge or publish this branch as production until security and integration tests pass.
- Do not run installer/upgrade/reboot actions on customer VPN VPS.
- Do not restart Xray/Nginx or alter existing admin/customer services during website development.
- Keep database, SMTP, payment, Cloudflare, and signing secrets on the backend VPS; never commit them or paste them into chat.
- No customer VPS, Xray service, production payment account, or existing production admin UI is changed by this repository work.
