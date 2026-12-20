# PionPerkasa API — staging deployment guide

This guide prepares a **separate staging API VPS**. It does not deploy to any existing live VPN/Xray VPS.

## Requirements

- Ubuntu 24.04+ or another supported Linux host, Docker Engine and Docker Compose plugin.
- A dedicated API hostname (for example, api.pionperkasa.my.id) with HTTPS terminating at Nginx/Caddy or Cloudflare Tunnel.
- PostgreSQL volume backups and secure secret storage.
- Do not share the live VPN panel host or its credentials with the API container during early staging.

## Local or isolated staging with Compose

1. Copy `backend/.env.example` to `backend/.env`.
2. Set a long random `POSTGRES_PASSWORD`, `ADMIN_EMAIL`, an Argon2id `ADMIN_PASSWORD_HASH`, `SETTINGS_ENCRYPTION_KEY`, exact `API_ALLOWED_ORIGINS`, and SMTP settings. Keep this file private.
3. Change `PUBLIC_SITE_URL` and `API_ALLOWED_ORIGINS` to the actual frontend origin before browser auth testing.
4. Run from repository root:

```bash
docker compose build
docker compose up -d
docker compose ps
docker compose logs --tail=100 api
curl -fsS http://127.0.0.1:8765/health
```

Compose runs Alembic migrations at API container startup for a single staging instance. For multi-instance production, run migrations as a separate one-shot deployment job to avoid concurrent schema upgrades.

## Reverse proxy / network

- API container is bound only to `127.0.0.1:8765`; keep it that way behind a local reverse proxy.
- Expose only SSH and HTTPS through the firewall. Do not publish PostgreSQL port 5432.
- Use valid TLS and Cloudflare Full (strict) if Cloudflare is in front; configure the proxy separately from this application.
- Forward the original `Host`, `X-Forwarded-Proto`, and client IP only through a trusted proxy. Do not blindly trust arbitrary client-supplied forwarding headers.
- Keep API CORS limited to exact HTTPS frontend origins. Cookie auth requires HTTPS, credentials and CSRF token.

## Operations and rollback

- Back up PostgreSQL before each schema or application release; test restore, not only backup creation.
- Check `alembic current`, API health, SMTP verification/recovery, admin login, member verification, session revocation, CSRF, catalog/order flow and audit entries.
- Keep a copy of the previous image/tag and application configuration for rollback. Do not roll back a schema migration without a reviewed downgrade/restore plan.
- Secrets must remain on the API VPS and must never be pasted into GitHub or chat. Back up `SETTINGS_ENCRYPTION_KEY` securely; encrypted payment/Cloudflare settings become unrecoverable if the key is lost.
- No payment gateway or VPN panel adapter is activated by this staging guide. Do not mark orders paid or provision VPN credentials until trusted payment verification and an isolated node integration are complete.
