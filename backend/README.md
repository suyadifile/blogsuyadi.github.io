# PionPerkasa Backend API

Separate FastAPI/PostgreSQL backend for the GitHub Pages frontend. This branch is work in progress and must not be exposed as production/customer API until the remaining security and workflow checks pass.

## Implemented in code
- `GET /health`: API health/version.
- `GET /api/public/catalog`: intentionally empty with `configured:false`; no fictional package names or prices.
- `POST /api/auth/register`: validates and normalizes email, Argon2 hashes password, creates pending member and sends verification email when SMTP is configured.
- `POST /api/auth/verify-email`: one-use, hashed 24-hour verification token activates member.
- `POST /api/auth/resend-verification`: generic response to avoid account enumeration.
- `POST /api/auth/login`: active/verified members only; random opaque HttpOnly secure cookie; DB stores only token digest.
- `GET /api/auth/session`, `POST /api/auth/logout`, `GET /api/member/profile`.
- `POST /api/auth/forgot-password`: generic response; sends 30-minute one-use reset link if account exists.
- `POST /api/auth/reset-password`: Argon2 hash replacement and revokes all active sessions.
- CORS allowlist and mutation Origin check; unknown API routes fail closed with HTTP 501.

## SMTP configuration
Copy `.env.example` to a private `.env` file on the API VPS and set real SMTP values locally. Do not commit secrets or paste them into chat. Signup returns HTTP 503 until SMTP host and sender address are configured. Mail delivery has not yet been validated against a real provider.

## Database
PostgreSQL is the intended production database. Initial Alembic migration creates `members`, `member_sessions`, and `member_tokens`. Set `DATABASE_URL` privately and review migration/backup before applying to a database with existing data.

## Local tests
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt pytest httpx
PYTHONPATH=. pytest -q
```

Tests are authored for registration/session lifecycle and email token/recovery behavior, but latest branch CI/test results are not yet confirmed.

## Still not implemented / not proven
1. Separate admin identities, authorization, MFA/step-up, and audit records.
2. Rate limiting, abuse controls, mail delivery throttling, and CSRF token validation.
3. Public/member/admin UI integration for verification and reset links.
4. API HTTPS domain and reverse-proxy configuration.
5. Real catalog/package rules, orders, payment provider/webhook reconciliation.
6. VPN provisioning adapter/job queue, safe retries, expiry, and audit.
7. Dedicated restricted Linux service user, deployment hardening, backup/restore, and browser E2E.

No customer VPS, Xray, payment account, or existing production admin UI was modified by these GitHub changes.
