# PionPerkasa VPN — Website & Backend Platform

Development branch for the PionPerkasa VPN public site, member portal, and separate FastAPI/PostgreSQL service backend.

## Branch and deployment status
- Active work: `build-full-functional-web`
- Draft PR #1: https://github.com/suyadifile/blogsuyadi.github.io/pull/1
- Do not merge/deploy this branch as production yet. Auth and SMTP code now exist, but the current CI/test run and real VPS/browser/provider validation must be completed first.
- Public GitHub Pages frontend API origin remains intentionally unset in `assets/config.js`; no live browser request goes to the staging API until HTTPS API URL is explicitly configured.

## Implemented frontend/backend work
- Public site and backend-driven catalog shell; no fake packages or prices.
- Member registration, email verification, resend verification, login, session/logout/profile, forgot/reset password API.
- Separate admin identity/session endpoints with opaque HttpOnly/Secure/SameSite cookie and Argon2 password verification.
- Admin login page connected to backend session verification; admin panel has dedicated session gate and logout.
- Admin Panel SMTP settings form: host, port, username/password, sender name/email, STARTTLS, save config, and test email send.
- SMTP credentials are Fernet-encrypted in backend database; GET settings only reveals whether password is configured, never the password.
- Member verification/resend and password reset emails use SMTP configuration saved from Admin Panel.
- Admin identity bootstrap CLI prompts for password rather than taking secret on command line.
- Added migration 0002 for admin users/sessions and encrypted system settings; added admin auth/SMTP tests.
- CI workflow now explicitly installs pytest and httpx before running test suite.

## Still unfinished / not proven
- Latest CI result after these admin and SMTP changes is not yet available; earlier CI attempt failed because workflow omitted pytest, and the workflow was corrected.
- MFA/step-up, rate limiting, CSRF tokens, admin audit trail, security review, backup/restore, and restricted backend service account.
- HTTPS API deployment, CORS/cookie production checks, browser E2E, and real SMTP provider test.
- Admin CRUD for public/member branding, announcements, package catalog, payment provider, SSL/Cloudflare, cache, members, nodes, provisioning jobs, and transactions.
- Member orders/deposits/wallet, payment integration/webhook reconciliation, and VPN account provisioning adapter/job queue.
- Production package pricing/rules are not invented or hardcoded.

## Security constraints
- Keep SMTP, database, payment, Cloudflare, and signing credentials on backend VPS only.
- Fernet key must remain private on VPS and securely backed up; if lost, stored SMTP secrets cannot be decrypted.
- Do not expose staging backend until HTTPS and security checks are done.
- No customer VPS, Xray, existing production admin UI, or production payment account was changed by this branch work.
