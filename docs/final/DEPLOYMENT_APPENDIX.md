# Deployment Appendix

## Deployment Target

Local Docker Compose for development and demo. This is **not** a production
hardened deployment.

## Architecture

```
┌──────────┐     ┌──────────┐     ┌──────────┐
│   DB     │◄────│ Backend  │◄────│ Frontend │
│ pgvector │     │ FastAPI  │     │ nginx    │
│ :5432    │     │ :8000    │     │ :8080    │
└──────────┘     └──────────┘     └──────────┘
     ▲                               ▲
     │  healthcheck                  │  same-origin proxy
     │  pg_isready                   │  /api → backend:8000
     └───────────────────────────────┘
```

Startup chain: `db (healthy) → backend (healthy) → frontend (started)`

## Services

| Service | Build | Entry Point | Port | Health Check |
|---------|-------|------------|------|-------------|
| `db` | `pgvector/pgvector:pg16` | PostgreSQL 16 + pgvector | 5432 | `pg_isready` |
| `backend` | `./backend/Dockerfile` | uvicorn on `0.0.0.0:8000` | 8000 | HTTP GET `/api/v1/health` |
| `frontend` | `./frontend/Dockerfile` | nginx production static build | 8080 | Host/browser reachability |

## Quick Start

```powershell
git clone <repo-url>
cd Campus_Lost&Found
cp .env.example .env
docker compose -f infra/docker-compose.yml up -d --build
docker compose -f infra/docker-compose.yml exec backend python -m alembic upgrade head
curl http://localhost:8000/api/v1/health
curl -s -o /dev/null -w "%{http_code}" http://localhost:8080
docker compose -f infra/docker-compose.yml exec backend python scripts/demo_seed.py --reset
```

## Compose Networking

The frontend Docker path uses same-origin browser requests:

- `VITE_API_BASE_URL=""` inside Compose (relative URL resolution).
- nginx serves the production static build directly; API calls use relative URLs.
- No CORS middleware needed — all browser traffic is on `localhost:8080`.

## Data Persistence

| Data | Storage | Persistence |
|------|---------|-------------|
| Database | Docker volume `db_data` | Persistent across restarts |
| Uploads | Named volume `uploads_data` mounted at `/app/uploads`; entrypoint ensures appuser (uid 1001) writability | **Durable** across normal container recreate/rebuild on the same host (G-PERSIST-01 corrected runbook). **Not** durable against `docker compose down -v` or volume delete. Not object storage. |
| Demo seed | Database (via `scripts/demo_seed.py`) | Deterministic reset available |

## Environment Variables

See `.env.example` for all supported variables.

Key variables:
- `DATABASE_URL` — defaults to `postgresql+psycopg://postgres:postgres@db:5432/campus_lost_found`
- `JWT_SECRET_KEY` — **must be changed for any shared deployment**
- `USE_LOCAL_AI` — set to `true` only for Mode 1 category suggestion demo
- `VITE_PROXY_TARGET` — Compose sets this to `http://backend:8000`

## Verification Sequence (Fresh Compose Smoke)

The authoritative full-stack verification used in Phase 13B/13C:

```powershell
docker compose -f infra/docker-compose.yml down
docker compose -f infra/docker-compose.yml up -d --build
docker compose -f infra/docker-compose.yml ps
docker compose -f infra/docker-compose.yml exec db pg_isready -U postgres -d campus_lost_found
docker compose -f infra/docker-compose.yml exec backend python -m alembic upgrade head
docker compose -f infra/docker-compose.yml exec backend python -m alembic current
curl http://localhost:8000/api/v1/health
curl -s -o /dev/null -w "%{http_code}" http://localhost:8080
docker compose -f infra/docker-compose.yml exec backend python scripts/demo_seed.py --reset
```

Then API probe and browser smoke:

```powershell
# API probe (login, feed, detail privacy, admin queue)
cd frontend
node node_modules/@playwright/test/cli.js test -c playwright.compose-smoke.config.ts
```

## Browser Smoke

Use the compose-safe Playwright config (Phase 13B):

```powershell
cd frontend
node node_modules/@playwright/test/cli.js test -c playwright.compose-smoke.config.ts
```

This config:
- Does not run Phase 12C global DB reset
- Does not launch its own web servers
- Points at the running Compose stack at `http://localhost:8080`

## Verification Order Rule

Running backend pytest targets (`pytest app/tests/test_phase12_*.py`) **mutates
the demo database**. After any backend test run, reseed before browser smoke:

```powershell
docker compose -f infra/docker-compose.yml exec backend python scripts/demo_seed.py --reset
```

## Limitations (Deployment)

- Frontend serves production static build via nginx (non-root) on port 8080.
- Upload persistence is ephemeral (no host volume mount).
- A reverse proxy + local TLS (Caddy, self-signed cert, HTTP→HTTPS redirect, CSP headers) is available via the Compose `proxy` profile (`docker compose --profile proxy up`). The default profile runs without it for simplified demo startup.
- Playwright E2E runs against host browser, not in Docker.
- Local AI (Mode 1) requires a separately running Ollama instance on the host.
