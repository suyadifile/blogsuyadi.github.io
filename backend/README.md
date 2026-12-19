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

## Admin authentication and SMTP settings
- Admin identities and cookie-backed sessions are separate from member accounts. Create the first admin interactively with `python scripts/create_admin.py` from backend root after applying migration 0002.
- Admin login: `POST /api/admin/auth/login`; session: `GET /api/admin/auth/session`; logout: `POST /api/admin/auth/logout`.
- SMTP settings are admin-session-only: `GET/PUT /api/admin/auth/smtp`; test send: `POST /api/admin/auth/smtp/test`.
- SMTP credentials are encrypted with Fernet before persistence. `ADMIN_SETTINGS_ENCRYPTION_KEY` is a private VPS-only Fernet key; losing it makes stored credentials unreadable. Never commit or send it in chat.
- Admin Panel now includes SMTP host, port, username, password, sender, STARTTLS, save, and test-send forms. Password is never returned by settings GET; blank password preserves existing secret.
- Member verification/resend and password reset email delivery use this stored Admin Panel configuration. Registration remains unavailable until SMTP host/from address are configured.
- Test-send success means the SMTP server accepted the message, not guaranteed inbox delivery; verify inbox and spam.
- Real SMTP provider testing has not yet been performed.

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
