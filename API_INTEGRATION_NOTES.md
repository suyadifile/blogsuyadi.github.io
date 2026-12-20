# PionPerkasa VPN Web Panel — Frontend / API Integration Notes

This repository hosts the static public website and panel UI on GitHub Pages. It is not the VPN server or backend. No credentials, payment secrets, private keys, or live customer records belong in this repository.

## Frontend routes
- `/` or `index.html`: public landing page and service catalog placeholder
- `member.html`: member dashboard, account list, trial/order request, billing/deposit, login/register/recovery
- `admin.html`: admin dashboard, members, VPN account lifecycle, servers/nodes, jobs, transactions, catalog, website/system settings, audit
- `admin-login.html`: static admin email/password login preview (no MFA)
- `assets/session-ui.js`: API-backed session status and logout UI on member/admin panel pages

## Current behavior
- Static responsive HTML/CSS/JS.
- Member/admin tables are empty states, not fabricated live records.
- Member registration/login/recovery/order/deposit forms attempt API requests only when `API_BASE_URL` is configured; otherwise they remain preview-only. Backend authentication routes now exist, while commerce and account-data APIs remain unimplemented.
- Package prices and business rules are not hardcoded as actual products.
- Admin preview is not protected by authentication and must not be treated as a production admin console. `admin-login.html` is only an auth UX scaffold; it does not secure `admin.html` or establish a trusted session by itself.
- UI assets shared by panels: `assets/panel.css`, `assets/panel.js`.

## Integration principles
1. Keep GitHub Pages as public frontend only; put API, authentication, billing, provisioning, and database in a separate backend.
2. Configure a single API base URL in a non-secret frontend config (for example `assets/config.js`) only when the backend endpoint is finalized. Public URLs are not secrets.
3. Use HTTPS and strict CORS allowlisting for the public site origin.
4. Use backend-managed secure sessions (prefer HttpOnly, Secure, SameSite cookies) or a documented token approach; never store admin secrets or payment gateway keys in localStorage or source code.
5. Admin login is standard email/password with no MFA. Backend currently verifies one environment-configured admin and stores session records; admin resource endpoints, role hierarchy, durable/shared rate limiting, and audit trail are still pending. Hiding buttons in frontend is not access control.
6. Validate all inputs server-side. Treat frontend validation as usability only.
7. Never report a payment as successful based only on browser redirect or user upload. Verify gateway/webhook server-side.
8. Provisioning actions should be asynchronous jobs with idempotency, status tracking, safe retries, and audit trail.
9. Only show a member their own accounts and configuration. Avoid logging credentials/config URIs in browser console or analytics.
10. Serve QR/config details only after authenticated API authorization; support revoke/rotate if backend policy allows.

## API adapter and authentication (partial implementation)
- `assets/config.js` exposes a public `API_BASE_URL` placeholder and request timeout. Keep it empty until the real HTTPS API origin is finalized. It must contain no secrets.
- `assets/api.js` provides `window.PionPerkasaApi` (`get`, `post`, `put`, `delete`, generic `request`) with JSON handling, timeout, structured errors, `credentials: include`, no-store cache, and redirect rejection.
- The adapter provides transport/error handling and stores a CSRF token in page memory when a backend session response returns it. It does not implement authorization, payment verification, or VPN provisioning. Member and admin login UI now call the auth routes when API origin is configured.
- Before enabling it, backend must define cookie/session and CSRF protections, CORS for `https://pionperkasa.my.id`, and a finalized API origin. Test on staging first.

## Suggested API resource contract (draft, not implemented)
- `GET /api/public/catalog`: active packages and public service terms
- `POST /api/auth/register`: registration request
- `POST /api/auth/verify-email`: email OTP/verification
- `POST /api/auth/login`: create member authenticated session
- `GET /api/auth/session`: return current member session status and safe display identity
- `POST /api/auth/logout`: invalidate member session server-side
- `POST /api/admin/auth/login`: administrator login with standard email/password (no MFA); create backend-managed session
- `GET /api/admin/auth/session`: return current admin session status and safe identity
- `POST /api/admin/auth/logout`: invalidate admin session server-side
- Admin login does not use an MFA verification endpoint
- `POST /api/auth/recovery`: password recovery request (generic response)\n- `POST /api/auth/reset-password`: consume one-time reset token and revoke existing member sessions
- `GET /api/member/profile`: authenticated member profile (frontend accepts direct object or `data` wrapper; display fields: `display_name`/`name`, `email`, `status`, `created_at`)
- `GET /api/member/accounts`: own VPN accounts (direct array or `data` wrapper with `items`/`accounts`; fields `username`/`account_name`/`name`, `server_name`/`server`, `status`, `expires_at`)
- `GET /api/member/orders`: own order history/status (direct array or `data` wrapper with `items`/`orders`)
- `GET /api/member/transactions`: own transaction history (direct array or `data` wrapper with `items`/`transactions`; fields `id`, `created_at`/`date`, `type`/`description`, `amount_label`/`amount`, `status`)
- `GET /api/member/profile`: authenticated member profile
- `GET /api/member/accounts`: own VPN accounts and lifecycle status
- `GET /api/member/accounts/{id}/config`: authorized configuration/QR response
- `POST /api/member/orders`: create trial/purchase order request
- `GET /api/member/orders`: own order history/status
- `POST /api/member/deposits`: create deposit/payment intent
- `GET /api/member/transactions`: own transaction history
- `GET /api/admin/dashboard`: role-protected operational summary
- `GET/POST /api/admin/members`: member listing and permitted management
- `GET/POST /api/admin/accounts`: account lifecycle requests
- `GET/POST /api/admin/servers` and `/api/admin/nodes`: server/node management
- `GET /api/admin/jobs`: provisioning job status
- `GET /api/admin/transactions`: admin transaction listing (read-only UI scaffold)
- `GET/POST /api/admin/catalog`: package catalog management
- `GET/POST /api/admin/settings`: non-secret website/system settings
- `GET /api/admin/audit`: permission-restricted audit log

## Contract conventions to decide with backend
- Frontend currently accepts direct JSON payloads or an object wrapper with `data`; list resources accept arrays or `items`/resource-named arrays. Backend should standardize one canonical response envelope.
- JSON request/response format and error envelope
- Pagination, filtering, sorting, and date/time format (UTC ISO 8601)
- Stable resource IDs and idempotency keys for order/payment/provisioning actions
- Session expiry, logout, CSRF protections, member email-verification/recovery token flow, and admin roles (no admin MFA)
- Account expiry semantics and Xray delete confirmation/retry behavior
- Package attributes and pricing are supplied by backend catalog, not frontend assumptions

## Deployment verification
Git commits confirm files were written to the repository. They do not alone prove GitHub Pages build success, DNS/custom-domain propagation, or live browser rendering. Verify Pages workflow and test desktop/mobile after publish.


## Response contract standardization (frontend guidance)
- Recommended success envelope: `{ data: resource, meta: {} }`; list endpoints should return `data` as an array. Existing member renderers tolerate direct payloads and limited `data`/`items` wrappers for compatibility.
- Recommended error envelope: `{ error: { code: "VALIDATION_ERROR", message: "Readable message", details: {} } }`. The adapter also reads a top-level `message` or a string/object `error` when available.
- HTTP status guidance: 401 unauthenticated, 403 forbidden, 404 route/resource missing, 409 state conflict, 422 validation, 429 rate limited, 5xx backend failure.
- `assets/api.js` rejects malformed JSON and empty non-204 responses, marks timeout/network/invalid-payload failures with structured codes, and sends the in-memory CSRF token on body requests. This is frontend transport validation, not proof that backend authorization is complete.
- `assets/api-ui.js` maps common HTTP statuses to consistent user-facing messages. Backend must still enforce authorization, validation, idempotency, payment confirmation, and ownership checks.


## Member dashboard summary (frontend draft)
- Dashboard active-account count uses only account status values `active` or `aktif` (case-insensitive); unknown statuses are not counted as active.
- Nearest expiry uses valid future `expires_at` timestamps from the member accounts response, parsed as date/time; expired or invalid timestamps are ignored. Backend should provide ISO 8601 timestamps with timezone.
- Pending transaction count uses explicit statuses `pending`, `menunggu`, `menunggu pembayaran`, or `awaiting_payment` (case-insensitive). Other statuses are not guessed as pending.
- Wallet balance is read only from `GET /api/member/wallet`, expected to return `balance` or `balance_label` directly or in a `data` wrapper. Currency and display formatting should be backend-defined; frontend does not calculate balance from transaction history.
- These are frontend contract drafts only. No backend endpoint or real customer data is confirmed live.


## Order / deposit frontend response handling
- A successful HTTP response is displayed as a backend response only; frontend must not imply payment is settled or VPN credentials are provisioned.
- Recommended order response: `{ "request_id": "...", "status": "pending_review", "message": "..." }`. The backend should return a stable order/request ID and a lifecycle status such as `pending_review`, `awaiting_payment`, `paid`, `provisioning`, `active`, `failed`, or `cancelled`.
- Recommended deposit response: `{ "deposit_id": "...", "status": "awaiting_payment", "payment_url": "...", "expires_at": "...", "message": "..." }`. Frontend should show the payment link only when it is a valid HTTPS URL from the trusted backend. Do not treat a browser redirect as proof of payment; payment status must be verified by backend webhook/provider reconciliation.
- If backend response lacks an identifier or explicit status, show a neutral “response received, status not provided” message. Avoid interpreting a 2xx response as final completion.
- Error responses should use the documented structured error envelope and expose safe user-facing messages only; never render raw stack traces or provider secrets.
- These are API contract recommendations, not evidence that backend order, billing, or payment processing exists.


## Member session UI and private-data gate (frontend scaffold)
- Member panel now hides dashboard, VPN account, wallet, and profile data areas until `GET /api/auth/session` confirms `authenticated: true` from the backend.
- Session response may be direct JSON or `{ data: ... }`; safe identity fields may include `display_name` or `email`. Any other response shape is treated as unauthenticated.
- Session status errors and preview mode remain fail-closed for private UI. The frontend does not store bearer tokens or session IDs; API adapter uses credentialed requests for backend-managed cookies.
- Logout is considered complete only after `POST /api/auth/logout` succeeds. A failed request keeps the UI in its current session state and displays an error.
- This is only a UI gate. It is not security enforcement: backend must validate session and ownership on every member API request and return 401/403 without exposing private data. A static GitHub Pages site cannot secure data already sent to a browser.
