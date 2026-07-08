# Docker Readiness

## Overview

This document describes the local Docker Compose setup for Campus Lost & Found.
It is intended for local development, demo, and submission verification. It is
not a production deployment guide.

Three always-on services are defined, plus one optional proxy-profile service:

| Service | Image / Build | Entry Point | Port |
| --- | --- | --- | --- |
| `db` | `pgvector/pgvector:pg16` | PostgreSQL 16 + pgvector | 5432 |
| `backend` | `./backend/Dockerfile` | uvicorn on `0.0.0.0:8000` | 8000 |
| `frontend` | `./frontend/Dockerfile` | nginx production static build | 8080 |
| `reverse-proxy` | `caddy:2.8-alpine` | local/internal TLS termination (profile `proxy`) | 8080 / 8443 |

## Quick Start

```bash
git clone <repo-url>
cd Campus_Lost&Found

cp .env.example .env

docker compose -f infra/docker-compose.yml up -d --build
docker compose -f infra/docker-compose.yml exec db pg_isready -U postgres -d campus_lost_found
docker compose -f infra/docker-compose.yml exec backend python -m alembic upgrade head
curl http://localhost:8000/api/v1/health
curl -s -o /dev/null -w "%{http_code}" http://localhost:8080
docker compose -f infra/docker-compose.yml exec backend python scripts/demo_seed.py --reset
```

Optional local TLS profile:

```bash
docker compose -f infra/docker-compose.yml --profile proxy up -d --build
curl -k https://localhost:8443/api/v1/health
curl -k https://localhost:8443/api/v1/health/ready
curl -k -I https://localhost:8443/
```

## Compose Networking

The compose startup chain is:

```text
db (healthy) -> backend (healthy) -> frontend (started)
```

The frontend Docker path serves the production build via nginx (non-root) on port 8080.
CORS is handled by same-origin browser requests: `VITE_API_BASE_URL=""` inside Compose.
In production mode, there is no Vite dev server — the nginx container directly serves
the static build output. API calls use relative URLs resolved against the same origin.

## Health Checks

| Service | Check |
| --- | --- |
| `db` | `pg_isready -U postgres -d campus_lost_found` |
| `backend` | in-container HTTP GET `http://localhost:8000/api/v1/health` |
| `frontend` | host/browser reachability on `http://localhost:8080` |
| `reverse-proxy` | optional host/browser reachability on `https://localhost:8443` |

## Environment Notes

Root `.env.example` is aligned with this path:

- `VITE_API_BASE_URL=` is blank by default.
- In development (host mode), Vite proxies `/api` to `http://localhost:8000`.
- In Compose, the nginx production container serves static files directly;
  Vite proxy variables (`VITE_PROXY_TARGET`) are not used by nginx.

Other backend/database variables still follow `.env.example`.

## Common Commands

```bash
docker compose -f infra/docker-compose.yml up -d --build
docker compose -f infra/docker-compose.yml logs backend --tail=80
docker compose -f infra/docker-compose.yml logs frontend --tail=80
docker compose -f infra/docker-compose.yml exec backend python -m alembic current
docker compose -f infra/docker-compose.yml exec backend python scripts/demo_seed.py --reset
docker compose -f infra/docker-compose.yml down
docker compose -f infra/docker-compose.yml down -v
```

## Limitations

- The frontend now serves a production static build via nginx (non-root) on port 8080.
- Uploads persist only as a single-host Docker named volume, not object storage.
- Local AI remains optional and host-specific.
- The existing Phase 12C Playwright config still resets the DB to the E2E seed.
  Use the separate Phase 13B compose-smoke config when you need browser proof
  against the Phase 12D demo seed.
