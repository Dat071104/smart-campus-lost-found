# Phase 13B: Production-Like Smoke Report

## Status

`VERIFIED`

Phase 13B proved the project can start from a fresh Docker Compose lifecycle
and reach a seeded, browser-testable demo state in this session.

## Scope

Included:

- Fresh Compose stop/start/build path.
- DB readiness, backend health, frontend reachability.
- In-container Alembic upgrade/current.
- In-container Phase 12D demo seed reset.
- Host API probe for seeded feed/detail/admin queue.
- Compose-safe Playwright smoke against the running Docker services.
- Narrow documentation accuracy fixes for Phase 12D/13A.

Excluded:

- No new product features.
- No new AI behavior.
- No schema or public API contract change.
- No nginx/SSL/production frontend serving stack.
- No upload persistence redesign.

## Real Blockers Found

### P1 fixed: demo seed credentials were unusable

The seeded users used `demo.invalid` addresses, but runtime auth validation
rejects special-use `.invalid` domains on login. The data showed Phase 12D demo
credentials could not authenticate through the public API/browser path.

Fix:

- Changed demo seed emails to `example.com`.
- Updated the demo/playbook/report docs to match.

### P1 fixed: Docker frontend browser path was not wired for same-origin API access

The first compose browser smoke failed because the Docker frontend path was
still effectively using an absolute backend URL. The fix stayed narrow and
config-only:

- Compose frontend now forces `VITE_API_BASE_URL=""`.
- Vite now proxies `/api` and `/health`.
- Compose frontend sets `VITE_PROXY_TARGET=http://backend:8000`.
- `.env.example` now matches the same-origin/proxy path.

### P2 verification caveat documented: backend pytest mutates the demo DB

Running the Phase 12A/12B backend pytest targets destroys the Phase 12D demo
seed state. For any browser smoke that is meant to prove the demo seed, rerun
`demo_seed.py --reset` after pytest and before Playwright.

## Commands Run And Results

### Preflight

| Command | Result |
| --- | --- |
| `git status --short` | Clean. |
| `git log --oneline -5` | `b8029e4`, `43e43b3`, `32b2674`, `5cc9380`, `345b790`. |
| `git show --name-status --format=short b8029e4` | Confirmed `.env.example`, `backend/.dockerignore`, `backend/Dockerfile`, `backend/pyproject.toml`, `docs/deploy/DOCKER_READINESS.md`, `docs/reports/phase13/phase13a_docker_readiness_report.md`, `frontend/.dockerignore`, `infra/docker-compose.yml`. |
| `docker compose -f infra/docker-compose.yml config` | Valid. |
| `docker compose -f infra/docker-compose.yml ps` | Existing stack was already up before fresh-smoke restart. |
| `docker compose -f infra/docker-compose.yml logs backend --tail=50` | Health endpoint 200s only; backend boot clean. |
| `docker compose -f infra/docker-compose.yml logs frontend --tail=50` | Vite dev server ready on port 5173. |
| `git ls-files | Select-String -Pattern '(\.env$|secret|token|api_key|apikey|private_key|credentials)' -CaseSensitive:$false` | No tracked secret-like file paths returned. |

### Fresh Compose Smoke

| Command | Result |
| --- | --- |
| `docker compose -f infra/docker-compose.yml down` | Stopped and removed containers/network without deleting volumes. |
| `docker compose -f infra/docker-compose.yml up -d --build` | Backend/frontend images rebuilt; `db`, `backend`, `frontend` started. |
| `docker compose -f infra/docker-compose.yml ps` | `db` healthy, `backend` healthy, `frontend` up. |
| `docker compose -f infra/docker-compose.yml exec db pg_isready -U postgres -d campus_lost_found` | `/var/run/postgresql:5432 - accepting connections` |
| `docker compose -f infra/docker-compose.yml exec backend python -m alembic upgrade head` | Completed successfully. |
| `docker compose -f infra/docker-compose.yml exec backend python -m alembic current` | `f1e2d3c4b5a6 (head)` |
| `curl http://localhost:8000/api/v1/health` | `{"status":"ok","service":"campus-lost-found-api"}` |
| `curl -s -o /dev/null -w "%{http_code}" http://localhost:5173` | `200` |
| `docker compose -f infra/docker-compose.yml exec backend python scripts/demo_seed.py --reset` | Completed; `users=4 posts=5 candidates=1 matches=1 conversations=1 reports=1`. |

### Seeded API Probe

Host probe result:

```json
{"user_login_status": 200, "me_status": 200, "feed_status": 200, "public_post_count": 5, "sample_detail_id": "1ac23ee7-8ce3-58fb-99ba-75acbdc6d362", "detail_status": 200, "private_fields_absent": true, "admin_login_status": 200, "reports_status": 200, "open_reports": 1, "sample_open_report_id": "e9c1db3e-b9ac-5508-bb47-06283b9c44b2"}
```

What this proves:

- Seeded lost-user login works.
- Public feed returns 5 active posts.
- Public feed/detail responses omit `description_private` and `raw_form_json_private`.
- Admin login works.
- Admin report queue contains at least one open report.

### Build / Tests / Browser Smoke

| Command | Result |
| --- | --- |
| `cd frontend; npm run build` | Passed. |
| `cd backend; .\.venv\Scripts\python -m pytest app/tests/test_phase12_admin.py app/tests/test_phase12_security_privacy.py -q` | `17 passed`, 1 Starlette deprecation warning. |
| `docker compose -f infra/docker-compose.yml exec backend python scripts/demo_seed.py --reset` | Rerun after pytest because pytest mutates the demo DB. |
| `cd frontend; node node_modules/@playwright/test/cli.js test -c playwright.compose-smoke.config.ts` | `3 passed (2.8s)` |

## Files Changed

| File | Purpose |
| --- | --- |
| `.env.example` | Aligned frontend env example with same-origin/proxy Docker path. |
| `backend/scripts/demo_seed.py` | Switched demo seed users to valid fake emails. |
| `docs/demo/DEMO_PLAYBOOK.md` | Updated seeded login credentials. |
| `docs/demo/DEMO_SEED_DATA.md` | Updated seeded login credentials/inventory. |
| `docs/deploy/DOCKER_READINESS.md` | Documented same-origin Docker frontend proxy behavior. |
| `docs/deploy/PRODUCTION_LIKE_SMOKE.md` | Added authoritative Phase 13B smoke procedure. |
| `docs/reports/phase12/phase12d_demo_seed_playbook_report.md` | Corrected seeded email documentation. |
| `docs/reports/phase13/phase13a_docker_readiness_report.md` | Corrected stale/inaccurate 13A report. |
| `docs/reports/phase13/phase13b_production_like_smoke_report.md` | Added this report. |
| `frontend/e2e/09-compose-smoke.spec.ts` | Added compose-safe browser smoke spec. |
| `frontend/playwright.compose-smoke.config.ts` | Added compose-safe Playwright config with no global reset/webServer. |
| `frontend/vite.config.ts` | Added `/api` and `/health` proxy via env-configurable target. |
| `infra/docker-compose.yml` | Forced same-origin frontend Docker path and backend proxy target. |

## Limitations

- Frontend still runs the Vite dev server, not a hardened production build path.
- Upload persistence is still ephemeral.
- This phase proved private fields are absent from public responses; it did not
  prove semantic stripping of every synthetic private-note string inside
  `description_public`.

## Self-Audit

| Question | Answer |
| --- | --- |
| Was compose started from a fresh lifecycle? | Yes. `docker compose ... down` then `up -d --build` ran in this session. |
| Did DB/backend/frontend pass health/reachability checks? | Yes. |
| Did migrations run inside Docker? | Yes. |
| Did demo seed run inside Docker after migrations? | Yes. |
| Did the seeded API probe prove fake demo posts and report exist? | Yes. |
| Did public API probe prove private fields are absent? | Yes. |
| Did Playwright/browser smoke run, and did it test demo seed or E2E seed? | Yes. It used the separate compose-smoke config and tested the restored demo seed, not the E2E seed. |
| Was the Phase 13A report corrected if stale? | Yes. |
| Were `.env`, `.agent_ops`, uploads, caches, dist, node_modules, model artifacts excluded? | Yes. |
| Were AI/vision/OCR/rewrite/title/soft-PII claims avoided? | Yes. |
| Are benefits/costs/risks/time horizon documented? | Yes. |

## Benefits

- Fresh Docker startup is now evidence-backed, not assumed.
- Browser smoke can target the real demo seed without hijacking the DB to E2E seed state.
- The final submission package can cite a narrower, more defensible deploy claim.

## Costs

- Added a small compose-specific Playwright harness and extra deploy docs.
- Verification now explicitly requires reseeding after DB-mutating backend tests.

## Risks

- Future changes to frontend proxy assumptions can break the Compose browser path again.
- The smoke remains local/demo-oriented because the frontend still runs in Vite dev mode.
- The seeded public descriptions still contain synthetic `[PRIVATE INFO]` marker text; do not overclaim semantic private-note stripping in Phase 13C without separate evidence.

## Time Horizon

This proof is sufficient for Phase 13C packaging on the current local/demo
deployment target. It is not a substitute for a real production deployment checklist.
