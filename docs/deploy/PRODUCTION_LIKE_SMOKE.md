# Production-Like Smoke

## Purpose

Phase 13B proves a clean Docker Compose path that is close enough to a fresh
local deploy to support final packaging claims:

`compose down -> compose up --build -> DB ready -> backend healthy -> frontend reachable -> alembic -> demo seed -> API probe -> browser smoke`

This is not production hardening. It is deploy-path proof for local/demo use.

## Authoritative Sequence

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

Then prove the seeded state:

- Login as `demo-lost-user@example.com` with `DemoPassword123!`.
- Verify the public feed returns 5 active `FAKE DEMO` posts.
- Fetch one seeded post detail and confirm `description_private` and
  `raw_form_json_private` are absent.
- Login as `demo-admin@example.com` and verify the admin queue contains at
  least one open report.

## Browser Smoke

Use the compose-safe Playwright config added in Phase 13B:

```powershell
cd frontend
node node_modules/@playwright/test/cli.js test -c playwright.compose-smoke.config.ts
```

This config:

- does not run the Phase 12C global DB reset
- does not launch its own backend/frontend web servers
- points at the already-running Compose frontend on `http://localhost:8080`

For the opt-in proxy profile, run the same smoke through HTTPS:

```powershell
docker compose -f infra/docker-compose.yml --profile proxy up -d --build
cd frontend
$env:PLAYWRIGHT_IGNORE_HTTPS_ERRORS="true"
node node_modules/@playwright/test/cli.js test -c playwright.proxy-smoke.config.ts
Remove-Item Env:PLAYWRIGHT_IGNORE_HTTPS_ERRORS
```

## Important Verification Order

`backend` pytest targets reuse the real DB and can destroy the demo-seed state.

If you run:

```powershell
cd backend
.\.venv\Scripts\python -m pytest app/tests/test_phase12_admin.py app/tests/test_phase12_security_privacy.py -q
```

rerun:

```powershell
docker compose -f infra/docker-compose.yml exec backend python scripts/demo_seed.py --reset
```

before any compose browser smoke that is supposed to prove the Phase 12D demo
dataset.

## Benefits

- Proves the app does not depend on a hand-started local backend/frontend path.
- Catches Docker-only regressions before final packaging.
- Keeps the browser smoke aligned to the demo seed instead of the E2E seed.

## Costs

- Longer verification cycle than host-only checks.
- Demo seed must be restored after DB-mutating backend tests.

## Risks

- Frontend serves a production static build via nginx (non-root) on port 8080.
- Upload persistence survives normal Compose restarts and recreates on one
  host, but it is still only a local Docker volume, not object storage.
- Public API proof here confirms private fields are absent, not that every
  synthetic private-note string is semantically stripped from `description_public`.

## Time Horizon

Use this sequence for Phase 13 closeout and final demo packaging. Replace it
with a true production deploy checklist only if the project later adds a real
production frontend serving path and deployment target.
