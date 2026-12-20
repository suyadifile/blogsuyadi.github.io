# Stage 1 — Repository Audit Findings (current branch snapshot)

Branch: `build-full-functional-web`
Audit basis: source files in this branch, including backend/app/main.py, admin_auth.py, catalog_orders.py, models.py, frontend route files, and API Contract v1. This is a source audit; no staging deployment or browser E2E was performed.

## Existing foundations
- Member registration, email verification, resend verification, login, cookie session, logout, profile, forgot/reset password.
- Admin password login, cookie session/logout, SMTP settings stored encrypted using Fernet key from VPS environment, SMTP test.
- Admin catalog create/list/update/soft-deactivate; public active catalog.
- Member creates order against active server-side catalog and sees own orders; admin can list orders.
- SQLAlchemy models include members, sessions, token records, admin users/sessions, settings, catalog products, member orders, payment events, and audit events.
- Password hashes use Argon2; session and one-time token values persisted as SHA-256 digests; order creation remains pending_payment and does not fake payment success.

## Critical gaps and risks

### P0 — Security and correctness
1. CSRF protection is not implemented consistently. Contract requires CSRF on mutating authenticated requests. Current CORS/origin middleware rejects only a present disallowed Origin; requests without Origin pass. Admin catalog mutation requires valid Origin, but SMTP PUT/test and admin auth routes do not uniformly enforce Origin/CSRF. SameSite cookies are defense-in-depth, not explicit CSRF coverage.
2. Admin RBAC/MFA/step-up absent. Admin auth uses a single active identity/session; no roles, MFA challenge, or step-up verification for sensitive actions.
3. Rate limiting and abuse controls absent in source. Registration, login, verification/resend, password reset, and SMTP test need throttling.
4. SMTP test response interpolates a truncated raw exception string; it may expose provider/host details. Return safe errors and log redacted diagnostics.
5. Member order lacks immutable product/terms snapshot and idempotency key. It stores product FK, price/currency and status, but not complete historical product/term/features snapshot; repeated submissions can create duplicate orders.
6. Order state transitions/payment are not implemented. No verified provider webhook, signature validation, event deduplication, amount/currency reconciliation, refund handling, or payment-to-order transition. PaymentEvent model alone is not an integrated payment system.
7. Member account/config, wallet/deposit/transactions endpoints are missing. Avoid fake UI data or assuming wallet/deposit rules without approval.
8. VPN provisioning/Node Agent absent. No durable provisioning queue, agent authentication/protocol, retry/idempotency, Xray adapter, or reconciliation. Order creation only records pending payment.
9. Admin audit coverage incomplete. Catalog changes and admin logout are audited, but login failures, SMTP settings changes/tests and future sensitive actions need consistent audit outcomes/correlation. Audit immutability/access controls need review.
10. Health endpoint is liveness only, not readiness. Staging should separately test DB/migration/dependency readiness without leaking secrets.

### P1 — Contract and product completeness
- Success/error envelope inconsistent: some routes use data, some HTTPException detail, and some direct JSONResponse error.
- Contract routes missing include member accounts/config, transactions, optional wallet/deposits, admin dashboard/member management/server/node/job/order-transaction-audit/settings APIs, payment webhook and provisioning APIs.
- Catalog currently assumes IDR and duration_days, but package/term/device/quota policy remains open; avoid assumptions and keep business rules configurable.
- No documented admin role permissions or approval workflow for product/price edits.
- Frontend integration needs route-by-route verification; preview/scaffold should visibly state when features are unconnected.

### P2 — Operations and release readiness
- Need staging runbook, secrets handling, HTTPS/cookie/CORS topology, backups/restore, migration/rollback plan, monitoring, log redaction, and incident response.
- Need unit/API contract/security tests, migration tests, provider sandbox tests, isolated Node Agent tests, and browser E2E evidence.
- CI passing confirms existing pytest suite only; it does not prove security controls, deployment, or full contract completeness.

## Suggested implementation sequence
1. Close CSRF/origin/session policy gaps and add rate limiting with tests.
2. Standardize API response/error handling and add order snapshot/idempotency.
3. Complete member account/order UX backed by real endpoints; wallet/deposit stay out until approved.
4. Add admin roles, MFA/step-up, audit coverage, settings/branding APIs.
5. Implement payment adapter/webhook in sandbox only, with signature verification, reconciliation, deduplication and tests.
6. Build durable provisioning queue and isolated Node Agent adapter; test against separate test node only.
7. Staging hardening, migration/backup/restore and browser E2E; deployment/live activation remains approval-gated.

## Explicitly not done
- No fresh VPS provisioned.
- No payment provider selected or live credentials added.
- No Xray/VPN account provisioned.
- No customer VPN VPS modified or restarted.
- No production deployment, key creation, or payment activation.
