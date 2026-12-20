# PionPerkasa VPN — Web Frontend & API Scaffold

This repository contains the public GitHub Pages website, member/admin panel UI, frontend API adapter, and an early FastAPI/PostgreSQL backend scaffold for PionPerkasa VPN.

## Repository components

- `index.html`: public marketing site and placeholder catalog
- `member.html`: member portal UI (login/register/recovery, account, order, wallet and profile sections)
- `admin-login.html`: administrator login UI scaffold (standard password login; no MFA)
- `admin.html`: administrative UI scaffold
- `assets/`: frontend API adapter, UI flow, session gate, styling and public config
- `backend/app/`: FastAPI health/catalog/session placeholder endpoints and SQLAlchemy schema
- `backend/migrations/`: Alembic initial PostgreSQL schema
- `backend/tests/`: tests asserting current scaffold behavior

## Current status — not production-ready

The frontend is a responsive UI scaffold. The API adapter and page flows exist, but the backend currently implements only health, an intentionally empty public catalog, and a fail-closed unauthenticated session response. Login, registration, email verification, recovery, logout, admin authentication, member/admin resources, payment, VPN provisioning, system settings, and audit operations are not implemented. Most panel forms are preview-only until a real backend endpoint is available.

The initial database migration defines members, sessions, and one-time token storage, but the authentication lifecycle does not yet use these tables. The backend README contains staging and security requirements.

**Do not expose this backend as a production customer API or enter real credentials/payment data into the preview pages.**

## Development

Backend requires Python 3.11+ (recommended) and PostgreSQL for persistent application data.

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Set a private DATABASE_URL in the environment or .env; never commit real credentials.
export DATABASE_URL="postgresql+psycopg://<least-privilege-user>:<password>@127.0.0.1:5432/<database>"
alembic upgrade head
PYTHONPATH=. pytest -q
uvicorn app.main:app --host 127.0.0.1 --port 8765
```

Do not apply migrations to a live database without a verified backup, reviewed migration SQL, and a dedicated staging rehearsal.

## Security / architecture rules

- GitHub Pages is frontend-only; authentication, authorization, payments, provisioning, and secrets belong in the separate backend.
- Configure a finalized HTTPS API origin in `assets/config.js` only when staging is ready. This value is public and must never contain secrets.
- Backend must enforce authentication, member data ownership, admin roles, secure password/session handling, login rate limits, CSRF protection, and audit server-side. Admin login uses standard security controls without MFA.
- Use secure backend-managed session cookies (HttpOnly, Secure, SameSite) and strict origin allowlisting.
- Verify payment only through provider-signed webhook/reconciliation; browser redirects are not proof of payment.
- Provision VPN accounts through isolated asynchronous jobs with idempotency, safe retries, expiry handling, and audit records. Never put VPN panel credentials in the frontend.
- Package prices, limits, and business rules must come from an approved backend catalog; do not invent package quota/device tiers in frontend code.
- Keep all live VPN/customer services isolated. No production VPS or live VPN service is modified by this repository's scaffold.

## Roadmap and acceptance criteria

See [PROJECT_STATUS.md](PROJECT_STATUS.md) for implemented scope, blockers, and the staged path to a safe release.
