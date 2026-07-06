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
- all other traffic is proxied to `frontend:5173`
- Caddy forwards websocket traffic, which keeps the Vite dev path compatible
  with proxied HMR in the default case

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

`Content-Security-Policy` is intentionally **deferred**. The data shows a
broken CSP on a Vite dev server is worse than an honest deferral, so CSP stays
on the later security-review track.

## Non-goals

- no public TLS certificates
- no DNS, load balancer, or real internet hostname
- no CDN or production frontend build/serving path
- no object-storage integration
- no monitoring or alerting stack
