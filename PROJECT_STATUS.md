# PionPerkasa VPN — Project Status and Release Roadmap

## Update 2026-12-21 — Member/Admin QRIS UI and CI

- Admin panel now includes a manual QRIS top-up review table connected to `GET /api/admin/topups`; pending submissions can be approved/rejected with an admin note through `POST /api/admin/topups/{id}/review`. Backend performs atomic pending-to-reviewed transition, ledger credit and audit record; duplicate review returns conflict and does not credit twice.
- Member deposit form now matches `POST /api/member/topups` fields (`amount`, `payer_name`, `reference_note`, optional `proof_url`); QRIS instructions load from `GET /api/public/payment-info`, and authenticated members can view top-up history from `GET /api/member/topups`.
- UI changes are frontend wiring only; QRIS still requires operator-configured QRIS image/owner and a real backend deployment. This branch has not been merged or deployed to the production domain/VPS.
- CI runs #481 through #485 verified SUCCESS for the recent order-state and QRIS UI changes. Runs #482–#485 cover the latest admin/member QRIS changes.

Last reviewed: 2026-12-20
Branch: `work/pionperkasa-production-readiness`

## Verified repository state

- Public homepage has been replaced with a responsive branded PionPerkasa VPN landing page (hero, feature overview, backend-fed catalog state, how-it-works, FAQ and member portal CTAs). Final legal/service terms, support channels, and real package/pricing catalog remain awaiting owner decisions.
- Frontend API adapter supports JSON requests, timeout/error handling, credentialed requests, no-store caching, and redirect rejection.
- Member private sections are hidden by default and shown only after the frontend session UI receives a positive backend session check. This is a UI privacy gate, not an authorization boundary.
- Admin/member flows can make selected API GET/POST calls when a public API origin is configured; backend enforcement remains mandatory.
- FastAPI backend has `GET /health`, dynamic public catalog/settings, member session/profile/order request endpoints, admin session/dashboard/member list/catalog/orders/settings/audit endpoints.
- Member registration, email verification, Argon2id password login, server-side sessions, logout, password recovery/reset token routes, and CSRF validation are now implemented. Email sending requires SMTP secrets and fails closed if unconfigured.
- Admin login/session/logout, dashboard/member listing, package catalog CRUD, order review status, settings persistence and audit endpoint are implemented with standard email/password and Argon2id hash supplied by environment; no MFA/OTP/WebAuthn step-up. Payment/Cloudflare secrets are encrypted server-side and never returned in API responses. Payment settlement, wallet, account lifecycle and VPN provisioning routes remain unimplemented.
- SQLAlchemy schema and five Alembic migrations cover member/auth sessions/tokens, admin sessions, system settings/audit, catalog/orders and persistent login throttles.
- GitHub Actions CI runs Python compileall, all Alembic migrations against clean SQLite, frontend JavaScript syntax checks and pytest. The latest observed full CI run at commit `78ce8039` passed: Python compileall, all five Alembic migrations on clean SQLite, frontend JS and inline HTML JS syntax checks, Docker image build, and 20 pytest tests including auth lifecycle, settings/secret masking, catalog CRUD and member order review. Subsequent documentation-only updates are awaiting the next run.
- `assets/config.js` API base URL is blank; frontend remains preview mode.
- Dockerfile and Compose staging setup added; API binds localhost behind reverse proxy, PostgreSQL is private, and staging guide explicitly avoids live VPN/Xray systems.
- No live backend VPS, payment gateway, VPN panel, or production customer services are connected through this repository.

## Release blocker status

**Not production-ready.** UI scaffolds, a transport adapter, and database schema do not constitute a working commercial VPN service. Production readiness requires functional server-side implementation and test evidence for the modules below.

## Work plan (ordered, with acceptance criteria)

### 0. Repository and architecture audit
- Confirm actual repository paths, UI-to-API contracts, DB schema, migration, dependencies, CI and branch/deployment setup.
- Remove stale template documentation and publish a verified status/roadmap.
- Acceptance: docs accurately describe shipped code and explicitly distinguish preview, staging, and production.

### 1. Public website and catalog
- Finish responsive public pages, accessibility, SEO, branded metadata/favicon, legal/service terms and contact/support flow.
- Load published catalog only from backend; no guessed prices, package limits, or business rules.
- Acceptance: mobile/desktop browser checks, no console errors, all links and public catalog states tested.

### 2. Member identity and authentication
- Registration, normalized unique email, password hashing with Argon2id, email verification token issuance/expiry/one-time consumption, login, secure session creation/rotation/revocation, logout, recovery, password reset, throttling and generic anti-enumeration responses.
- HttpOnly + Secure + SameSite cookies, CSRF strategy, session expiry, rate limits and security audit events.
- Partial implementation now committed: register, verify-email, login/session/logout, recovery/reset, Argon2id, raw token digest storage, session expiry and revocation, secure cookies, CSRF check, SMTP verification/recovery.
- Remaining: load/concurrency test and abuse monitoring for DB throttling, test expired/reused reset tokens and complete session lifecycle, production mail delivery verification, and frontend UX polish.
- Acceptance: positive/negative integration tests, expired/reused tokens rejected, logout invalidates session, no private response without valid session.

### 3. Member portal APIs
- Partial: member profile, own order history, order request creation against an active backend catalog package with price/name snapshots, and admin order review status.
- Remaining: own VPN account list/details/config QR, wallet/transaction views, deposit/payment intents, payment verification, and provisioning integration.
- Server-side ownership check on every endpoint; only safe display data returned; secrets/config exposed only with authorization.
- Acceptance: member A cannot access member B's records/config; UI states for empty/loading/error/pending are correct.

### 4. Admin identity and control plane (standard security, no MFA)
- Admin standard email/password login (no MFA), Argon2id hash supplied by environment, secure backend-managed sessions, HttpOnly + Secure + SameSite cookies, session expiry/revocation. Database-backed login throttling (10 attempts per IP/email over 15 minutes, 15-minute block) is implemented; load/concurrency tests and abuse monitoring remain.
- Role/permission checks on every admin API route; CSRF protection and strict origin validation for cookie-authenticated mutations; server-side input validation; audit trail for sensitive actions.
- No MFA, WebAuthn, OTP step-up, or other multi-factor login requirement. Keep the flow simple and fast.
- Dashboard, members, accounts, servers/nodes, jobs, transactions, catalog, settings and audit APIs.
- Partial: admin login/session/logout, CSRF checks, read-only dashboard/member list, safe settings GET/PUT, encrypted write-only secrets, and settings audit events. Admin provisioning, admin roles, durable/shared rate limits, other protected mutations and login/security audit remain.
- Acceptance: authorization tests, brute-force/rate-limit tests, session invalidation tests, CSRF tests, sensitive changes auditable, and no frontend-only access control.

### 5. Catalog, orders, billing and payment
- Partial: backend-owned package catalog with admin create/update, public active package list, member order requests, price/name snapshots, admin review statuses and audit events.
- Remaining: order idempotency, payment intents, trusted provider integration, signed webhook validation, replay protection, reconciliation, refunds and failed/expired states.
- Provider webhook signature validation, replay protection, event deduplication, reconciliation, refund/failed/expired states and audit.
- Admin UI may configure non-secret settings; provider secrets stay in server-side secret storage.
- Acceptance: sandbox provider end-to-end tests; browser redirect never marks payment paid; duplicate webhook does not duplicate credit/order.

### 6. VPN provisioning and lifecycle
- Isolated server/node adapter; queue/worker; idempotent create/update/delete; status and retry; expiry enforcement; job logs and audit.
- Never expose VPN panel credentials or private config to frontend; never operate live production services during development without explicit permission.
- Acceptance: isolated test-node E2E, failed operation retry safety, duplicate jobs harmless, expired account deletion behavior explicitly approved and tested.

### 7. System settings and plugin extensibility
- Partial: persisted site name/logo/favicon URL, hero/member copy, announcement, payment provider, SSL mode and Cloudflare zone/token settings. Payment and Cloudflare tokens use Fernet encryption and are write-only/masked. Setting changes create audit events; public homepage loads safe copy/announcement settings.
- Remaining: apply Cloudflare SSL/DNS changes via approved API integration, cache cleanup action, plugin registry/runner, frontend member copy application, full settings validation and operational testing.
- Acceptance: persisted settings, permission tests, secrets never returned in API responses or committed.

### 8. Operations and release
- Separate staging VPS/database; least-privilege service accounts; HTTPS, strict CORS, backups/restore rehearsal, migrations, monitoring, log redaction, health/readiness checks and incident/recovery docs.
- Verify GitHub Pages workflow, custom domain, DNS/TLS and live browser on desktop/mobile.
- Acceptance: reproducible staging deploy, tested rollback/restore, E2E pass, security review, explicit owner approval before production release.

## External decisions / inputs required before production

- Final API hostname and staging VPS/network details.
- Email provider/SMTP or transactional email service for verification/recovery.
- Approved package catalog, price/currency, service terms, trial rules, account lifecycle policy and customer support flow.
- Payment gateway/provider, merchant onboarding, webhook URL, sandbox credentials (entered only in secret storage).
- VPN provisioning API contract, target test node and explicit permission for any service changes.
- Admin identities/roles and chosen secret-management method.

Do not infer these values or embed secrets in the repository. When inputs are unavailable, implement safely with disabled/unconfigured states and test those states rather than claiming production functionality.
