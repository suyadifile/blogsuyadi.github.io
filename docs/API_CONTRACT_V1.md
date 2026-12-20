# PionPerkasa VPN — API Contract v1 (Architecture Baseline)

Status: design baseline for implementation; not a claim that all endpoints exist.
Repository: suyadifile/blogsuyadi.github.io
Branch: build-full-functional-web
Frontend: GitHub Pages. Backend/database: separate fresh VPS. Existing customer VPN VPS is out of scope and must remain untouched during development.

## Contract rules

- API origin is a future HTTPS origin (planned `api.pionperkasa.my.id`); keep `assets/config.js` unset until staging is secured.
- JSON UTF-8, timestamps ISO 8601 UTC, stable UUID resource IDs.
- Success envelope: `{ "data": ..., "meta": {} }` (meta optional).
- Error envelope: `{ "error": { "code": "MACHINE_CODE", "message": "Safe user-facing message", "details": {} } }`.
- HTTP: 400 malformed request, 401 unauthenticated, 403 forbidden/origin/CSRF, 404 missing resource, 409 conflict/idempotency conflict, 422 validation, 429 throttled, 5xx server/provider issue.
- Frontend is not trusted for price, payment state, permissions, expiry, provisioning or account status.
- All member resources are ownership-checked server-side. Admin routes enforce server-side roles, step-up/MFA for sensitive actions, CSRF protection, rate limits and audit.
- Mutating requests require a valid session and CSRF protection. Use HttpOnly, Secure, SameSite cookies where deployment topology supports them; document exact cookie scope/CORS before staging.
- Never log passwords, session tokens, payment secrets, VPN config URIs or private signing keys.

## Resource and endpoint map

### Public / authentication
- `GET /health` — liveness only; no secret/config/database detail.
- `GET /api/public/catalog` — active public packages/terms from backend catalog; no hardcoded product/pricing assumptions in frontend.
- `POST /api/auth/register` — create pending-verification member; generic safe response and abuse controls.
- `POST /api/auth/verify-email` — consume single-use, expiring verification token.
- `POST /api/auth/resend-verification` — generic response to prevent account enumeration; throttled.
- `POST /api/auth/login` — verify credentials, rotate/create opaque session; generic failure.
- `GET /api/auth/session` — authenticated flag and safe identity only.
- `POST /api/auth/logout` — revoke server-side session.
- `POST /api/auth/forgot-password` — generic response; throttled.
- `POST /api/auth/reset-password` — consume single-use, expiring token; revoke existing sessions.
- Admin MFA challenge/verify is a separate design item; login must not silently bypass MFA.

### Member
- `GET /api/member/profile` — own safe profile.
- `GET /api/member/accounts` — own VPN accounts and lifecycle status only.
- `GET /api/member/accounts/{account_id}/config` — authorized config/QR delivery; avoid URL/log leakage.
- `POST /api/member/orders` — create purchase intent from active server-side product; snapshot price/terms at creation.
- `GET /api/member/orders` — own orders/status.
- `POST /api/member/deposits` — create payment intent only if the chosen payment model supports deposits; do not implement wallet assumptions before business rules are approved.
- `GET /api/member/transactions` — own payment ledger entries.
- `GET /api/member/wallet` — only if wallet is explicitly approved and backed by ledger rules.

### Admin
- `POST /api/admin/auth/login`, `GET /api/admin/auth/session`, `POST /api/admin/auth/logout` — separate admin session and audit.
- `GET/POST/PUT/DELETE /api/admin/catalog[/{product_id}]` — manage catalog; destructive operation should normally deactivate, preserving historical order snapshots.
- `GET /api/admin/dashboard` — authorized operational summary.
- `GET/POST /api/admin/members` and member-specific actions — role-limited member management.
- `GET/POST /api/admin/servers`, `GET/POST /api/admin/nodes` — inventory/configuration only; secrets masked and stored server-side.
- `GET /api/admin/jobs`, `GET /api/admin/jobs/{job_id}` — provisioning job status.
- `GET /api/admin/orders`, `GET /api/admin/transactions` — operational and financial views with access control.
- `GET /api/admin/audit` — append-only/security-controlled audit view.
- `GET/PUT /api/admin/settings` — public branding, announcement, public/member wording and non-secret settings.
- Payment provider credentials are write-only/masked in UI; encryption key stays in VPS environment/secret store, never in repository.

### Payment provider
- `POST /api/payment/webhooks/{provider}` — provider signature verification, event deduplication, amount/currency/order matching, transactional state change and audit.
- Browser redirect or uploaded receipt is never proof of paid status.
- Webhook processing is idempotent; duplicates return accepted/no-op. Mismatched amount/currency/order is rejected and flagged.
- Provider choice, live credentials and production activation require explicit approval.

### Provisioning / VPN Node Agent
- Backend creates durable job with unique idempotency key after payment is verified (or approved manual/admin flow).
- Agent authenticates server-to-server using a scoped credential/mTLS or signed request; never exposed to browser.
- Agent accepts a versioned command, validates it, performs only permitted action and returns job ID/result; no arbitrary shell execution.
- Job states: `queued`, `running`, `succeeded`, `retryable_failed`, `failed`, `cancelled`.
- Order lifecycle baseline: `pending_payment`, `paid`, `provisioning`, `active`, `failed`, `cancelled`, `expired`, `refunded`. State transitions must be explicit, audited and idempotent.
- Backend reconciles agent result before displaying active account/config to member. Retry policy must avoid duplicate account creation.
- Integration must target a separate test node first. Do not connect to or modify the existing customer VPN VPS during development.

## Data model baseline

Existing entities to review/retain where appropriate: Member, MemberSession, MemberToken, AdminUser, AdminSession, SystemSetting, CatalogProduct, MemberOrder, PaymentEvent, AdminAuditEvent.

Required logical records/fields (migration design to follow):
- Catalog product: stable ID, slug, display name, description, currency, price in integer minor units, term/duration, features, active/draft state, revision.
- Order: stable ID/number, member, product reference, immutable product/price/terms snapshot, currency/amount, state, timestamps, idempotency key.
- Payment: provider, provider transaction/event IDs (unique), order, amount/currency, verification state, raw event reference or redacted metadata, timestamps.
- Provisioning job: order, action/version, unique idempotency key, state, attempts, safe error code, node reference, timestamps.
- VPN account: backend-owned ID, member/order/node references, provider/Xray identifier, status, created/expiry timestamps; sensitive config stored/retrieved with controlled access.
- Ledger/transactions: immutable debit/credit entries if wallet or deposit feature is approved; balance must derive from ledger, not frontend calculations.
- Audit event: actor, action, target, outcome, request/correlation ID, timestamp, redacted detail.

No product price, quota, device limit or package policy is finalized by this document. Read current approved business rules before implementing those fields.

## Implementation order / acceptance gates

1. Freeze and audit current route/model/frontend usage; map every existing endpoint and mismatch.
2. Standardize shared response/error/session/CSRF contract and repair test isolation (per-test database/session; no cross-module global DB leakage).
3. Complete public catalog + member auth/profile/account/order flows against contract.
4. Complete admin UI/API with role/permission enforcement and audit; preview mode must remain visibly preview until API connected.
5. Implement payment provider adapter, webhook verification, idempotency and reconciliation; test with provider sandbox.
6. Implement durable job queue and isolated VPN Node Agent; test only on a separate test node.
7. Run unit, API contract, security, migration, provider sandbox, agent integration and browser E2E tests; report evidence and known gaps. Deployment/live activation requires explicit approval.

## Open decisions before production implementation

- Payment provider and whether wallet/deposit exists.
- Product term/expiry, renewal vs new account, device policy and any quota limits.
- Admin roles and MFA/step-up policy.
- Backend/API VPS OS, network layout, backup and recovery objectives.
- Agent protocol and supported New-Main/Xray operations.
- Staging domains, cookie/CORS topology and frontend deployment routing.
