# Docker Readiness

## Overview

This document describes the local Docker Compose setup for Campus Lost & Found.
It is designed for local development and demo use, not production deployment.

Three services are defined:

| Service   | Image / Build               | Entry Point                 | Port  |
|-----------|-----------------------------|-----------------------------|-------|
| `db`      | `pgvector/pgvector:pg16`    | PostgreSQL 16 + pgvector    | 5432  |
| `backend` | `./backend/Dockerfile`      | uvicorn on `0.0.0.0:8000`  | 8000  |
| `frontend`| `./frontend/Dockerfile`     | Vite dev server             | 5173  |

---

## Prerequisites

- Docker Desktop (Windows / macOS) or Docker Engine + Docker Compose (Linux)
- Git

---

## Quick Start

```bash
# 1. Clone the repository
git clone <repo-url>
cd Campus_Lost&Found

# 2. Copy environment example (edit secrets before production use)
cp .env.example .env

# 3. Start all services
docker compose -f infra/docker-compose.yml up -d --build

# 4. Verify DB is healthy
docker compose -f infra/docker-compose.yml exec db pg_isready -U postgres -d campus_lost_found

# 5. Run database migrations
docker compose -f infra/docker-compose.yml exec backend python -m alembic upgrade head

# 6. Verify backend health
curl http://localhost:8000/api/v1/health

# 7. Verify frontend is reachable
curl -s -o /dev/null -w "%{http_code}" http://localhost:5173

# 8. Load demo seed data (optional)
docker compose -f infra/docker-compose.yml exec backend python scripts/demo_seed.py --reset
```

---

## Service Health Checks

| Service   | Type     | Check                                           | Start Period |
|-----------|----------|-------------------------------------------------|-------------|
| `db`      | built-in | `pg_isready -U postgres -d campus_lost_found`   | none        |
| `backend` | HTTP     | `GET /api/v1/health` via `urllib` in-container  | 30s         |
| `frontend`| none     | Vite dev server starts when backend is healthy  | n/a         |

The compose dependency chain is:

```
db (healthy) → backend (healthy) → frontend (started)
```

---

## Environment Variables

All variables have safe defaults in `docker-compose.yml`. Override via `.env` file in the repository root.

See `.env.example` for the full list of supported variables.

---

## Data Persistence

- **Database**: PostgreSQL data is stored in a named Docker volume `db_data`.
- **Uploads**: The `uploads/` directory is created inside the backend container at `/app/uploads`. To persist uploads across restarts, mount a host volume or add a named volume to the backend service.
- **Demo seed data**: Run `scripts/demo_seed.py --reset` to repopulate the database with deterministic demo data.

---

## Common Commands

```bash
# Build and start all services
docker compose -f infra/docker-compose.yml up -d --build

# View logs
docker compose -f infra/docker-compose.yml logs -f
docker compose -f infra/docker-compose.yml logs backend --tail=80

# Run migrations
docker compose -f infra/docker-compose.yml exec backend python -m alembic upgrade head

# Check migration status
docker compose -f infra/docker-compose.yml exec backend python -m alembic current

# Load demo seed data
docker compose -f infra/docker-compose.yml exec backend python scripts/demo_seed.py --reset

# Run backend tests
docker compose -f infra/docker-compose.yml exec backend python -m pytest app/tests/ -q

# Stop all services
docker compose -f infra/docker-compose.yml down

# Stop and remove volumes (destroys all data)
docker compose -f infra/docker-compose.yml down -v
```

---

## Local Development vs Docker

For active development, you may prefer to run services outside Docker:

```bash
# Backend (in backend/)
.venv\Scripts\python -m uvicorn app.main:app --reload

# Frontend (in frontend/)
npm run dev
```

When running locally:
- Backend connects to `localhost:5432` (use `DATABASE_URL` in a local `.env`)
- Frontend uses the Vite proxy (`/api` → `http://localhost:8000`)
- Docker Compose is still useful for the DB service: `docker compose -f infra/docker-compose.yml up -d db`

---

## Limitations

- **Not production-ready**: No reverse proxy (nginx/Caddy), no SSL/TLS, no process manager, no log rotation.
- **Frontend runs dev server**: The frontend runs Vite's dev server (`npm run dev`), not a production build. For production, a separate nginx stage should serve the static `dist/` output.
- **Upload persistence**: Uploads are ephemeral inside the container. Persistent upload storage requires a volume mount.
- **Local AI**: If `USE_LOCAL_AI=true`, configure `LOCAL_AI_URL` to point to the host machine's Ollama instance (use `http://host.docker.internal:11434` on Docker Desktop).
- **Playwright E2E**: The Playwright test suite requires the backend and frontend running on the host (not in Docker) due to browser access requirements.
