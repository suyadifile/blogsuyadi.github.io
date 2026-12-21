# PionPerkasa VPN — Frontend/API Integration

GitHub Pages hosts the static public website and member/admin UI. FastAPI/PostgreSQL belongs on a separate backend host. No secrets, private keys, payment credentials or live customer records belong in this repository.

## Frontend routes

- `index.html`: branded landing page, public settings and active catalog loaded from API when configured
- `member.html`: register, login, recovery/reset, profile and order request/history; wallet, VPN account list and transaction APIs are not implemented
- `admin-login.html`: standard admin email/password login, no MFA
- `admin.html`: admin dashboard/member list, catalog CRUD, order review, settings, integration overview and audit events

## API adapter

- `assets/config.js` contains public `API_BASE_URL` and timeout settings. API origin is intentionally blank until staging is approved.
- `assets/api.js` supports GET/POST/PUT/DELETE, JSON, timeout, structured errors, credentialed requests, no-store caching, redirect rejection and in-memory CSRF token capture.
- Cookie auth requires HTTPS, exact CORS origins, secure session cookies and CSRF headers. Frontend hiding is not authorization; every protected route checks the backend session.
- Admin login uses standard password login without MFA. A single admin identity is configured privately in environment variables.

## Implemented API routes

### Public
- `GET /health`
- `GET /api/public/settings`: safe site name/logo/favicon/copy and published announcement; never returns secret settings
- `GET /api/public/catalog`: active packages from admin-managed catalog

### Member auth / profile / orders
- `POST /api/auth/register`
- `POST /api/auth/verify-email`
- `POST /api/auth/login` (requires CSRF token obtained from session endpoint)
- `GET /api/auth/session`
- `POST /api/auth/logout`
- `POST /api/auth/recovery` (generic anti-enumeration response)
- `POST /api/auth/reset-password` (single-use token and session revocation)
- `GET /api/member/profile`
- `GET /api/member/orders`
- `POST /api/member/orders` (active catalog package; order starts `pending_review`, no payment or VPN provisioning)

### Admin
- `POST /api/admin/auth/login` (CSRF token required; no MFA)
- `GET /api/admin/auth/session`
- `POST /api/admin/auth/logout`
- `GET /api/admin/dashboard`
- `GET /api/admin/members`
- `GET /api/admin/catalog`, `POST /api/admin/catalog`, `PUT /api/admin/catalog/{id}`
- `GET /api/admin/orders`, `PUT /api/admin/orders/{id}` (review statuses only; cannot mark paid)
- `GET /api/admin/settings`, `PUT /api/admin/settings`
- `GET /api/admin/audit`

Unknown account, wallet, payment, provisioning and server/node APIs return 501 rather than fake success.

## Security implementation and limits

- Member passwords use Argon2id; email verification and reset tokens are random, single-use, expiring and stored as digests.
- Session token values are random and stored hashed server-side; sessions expire and can be revoked. Password reset revokes member sessions.
- Login throttling is persisted by hashed IP/email key: 10 attempts in 15 minutes trigger a 15-minute block. Abuse monitoring and concurrency/load testing remain pending.
- CSRF token is returned from the session endpoint and held in frontend memory; login and cookie-authenticated mutations require it.
- Admin settings store payment API/webhook secrets and Cloudflare token encrypted with Fernet under private `SETTINGS_ENCRYPTION_KEY`; secret values are masked/write-only. Losing the encryption key makes stored secrets unrecoverable.
- Admin settings changes and catalog/order changes create audit events. Admin role hierarchy and login/security audit coverage are still limited.
- Cloudflare SSL settings currently store configuration only; no DNS/SSL API action is performed.

## Production blockers

- Real SMTP delivery and browser E2E.
- Admin user/role management and expanded audit.
- Trusted payment gateway integration, signed webhooks, replay protection and reconciliation.
- VPN node/panel adapter, provisioning worker, account lifecycle/expiry, retries and safe deletion.
- Wallet/deposit, cache cleanup, plugin registry/adapter activation.
- Approved package terms/pricing, support contacts, legal/service policies.
- Staging backup/restore, TLS/CORS/cookie review and production security review.

Do not configure a production API URL or enter live customer/payment credentials until the backend has passed staging acceptance and security review.
