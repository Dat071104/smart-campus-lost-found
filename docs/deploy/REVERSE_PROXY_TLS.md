# Reverse Proxy + Local TLS Profile

## Purpose

`infra/docker-compose.yml` now includes an **opt-in** `proxy` profile that adds
a Caddy reverse proxy in front of the existing `frontend` and `backend`
services.

This is **production-structure proof via Compose**, not a real cloud deployment:

- default Compose behavior stays unchanged
- TLS is terminated locally by Caddy
- certificates are generated and stored inside Docker named volumes
- no private keys or cert files are committed
- no public CA or internet-facing trust is configured here

## What the profile does

- HTTP listener on `PROXY_HTTP_PORT` (default `8080`) redirects to HTTPS
- HTTPS listener on `PROXY_HTTPS_PORT` (default `8443`) uses `tls internal`
- `/api/*` and `/health*` are proxied to `backend:8000`
- all other traffic is proxied to `frontend:8080` (nginx serving the production
  static build; this is the M3.5 multi-stage Docker image, not the old Vite
  dev server)
- Caddy forwards websocket traffic

## Environment knobs

Root `.env.example` documents the profile variables:

- `PROXY_HOST=localhost`
- `PROXY_HTTP_PORT=8080`
- `PROXY_HTTPS_PORT=8443`

Optional HMR overrides exist only for troubleshooting unusual browser or
network setups:

- `VITE_HMR_PROTOCOL`
- `VITE_HMR_HOST`
- `VITE_HMR_CLIENT_PORT`

Leave those blank unless the default proxied HMR socket fails.

## Start commands

Default path remains unchanged:

```powershell
docker compose -f infra/docker-compose.yml up -d --build
```

Opt in to the proxy profile:

```powershell
docker compose -f infra/docker-compose.yml --profile proxy up -d --build
```

## Verification commands

Backend health through the HTTPS proxy:

```powershell
curl.exe -k https://localhost:8443/api/v1/health
curl.exe -k https://localhost:8443/api/v1/health/ready
```

Frontend reachability and HTTPS headers:

```powershell
curl.exe -k -I https://localhost:8443/
curl.exe -I http://localhost:8080/
```

Proxy-specific browser smoke:

```powershell
cd frontend
$env:PLAYWRIGHT_IGNORE_HTTPS_ERRORS="true"
node node_modules/@playwright/test/cli.js test -c playwright.proxy-smoke.config.ts
Remove-Item Env:PLAYWRIGHT_IGNORE_HTTPS_ERRORS
```

## Security headers included

The HTTPS site adds conservative headers that did not break the dev frontend in
local smoke:

- `Strict-Transport-Security: max-age=300`
- `X-Content-Type-Options: nosniff`
- `X-Frame-Options: DENY`
- `Referrer-Policy: strict-origin-when-cross-origin`
- `Permissions-Policy: camera=(self), microphone=(), geolocation=()`

`Content-Security-Policy` is **shipped** in the Caddyfile (added in the
security-review closeout, commit `0f2f31c`). The shipped policy:
- Allows `script-src 'self'` (no `unsafe-inline` / `unsafe-eval`).
- Retains `style-src 'self' 'unsafe-inline'` for legitimate inline styles.
- Verified zero browser console CSP violations against the production
  static build served through nginx.

> **Note**: The CSP applies to the **proxy profile only**. The default
> Compose path (no proxy) does not add CSP headers.

## Non-goals

- no public TLS certificates
- no DNS, load balancer, or real internet hostname
- no CDN or production frontend build/serving path
- no object-storage integration
- no monitoring or alerting stack
