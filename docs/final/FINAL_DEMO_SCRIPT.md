# Final Demo Script

This script guides a repeatable walkthrough of Campus Lost & Found using Docker
Compose and the deterministic Phase 12D demo seed.

---

## Prerequisites

- Docker Desktop (Windows/macOS) or Docker Engine + Compose (Linux)
- Git

---

## Step 1: Start the Stack

```powershell
git clone <repo-url>
cd Campus_Lost&Found

cp .env.example .env

docker compose -f infra/docker-compose.yml up -d --build
```

Verify all three services are running:

```powershell
docker compose -f infra/docker-compose.yml ps
```

Expected: `db` (healthy), `backend` (healthy), `frontend` (up).

---

## Step 2: Verify Infrastructure

```powershell
docker compose -f infra/docker-compose.yml exec db pg_isready -U postgres -d campus_lost_found
docker compose -f infra/docker-compose.yml exec backend python -m alembic upgrade head
docker compose -f infra/docker-compose.yml exec backend python -m alembic current
curl http://localhost:8000/api/v1/health
curl -s -o /dev/null -w "%{http_code}" http://localhost:8080
```

Expected:
- DB: `accepting connections`
- Alembic: `f1e2d3c4b5a6 (head)`
- Backend health: `{"status":"ok","service":"campus-lost-found-api"}`
- Frontend: `200`

---

## Step 3: Load Demo Seed Data

```powershell
docker compose -f infra/docker-compose.yml exec backend python scripts/demo_seed.py --reset
```

Expected output:
```
Phase 12D demo seed complete.
password=DemoPassword123!
Phase 12D demo seed inventory
users=4 posts=5 candidates=1 matches=1 conversations=1 reports=1
```

---

## Step 4: Verify Seeded State via API

Login as `demo-lost-user@example.com` / `DemoPassword123!`:

```powershell
curl -s -X POST http://localhost:8000/api/v1/auth/login ^
  -H "Content-Type: application/json" ^
  -d "{\"email\": \"demo-lost-user@example.com\", \"password\": \"DemoPassword123!\"}"
```

Expected: `200` with `access_token`.

Fetch the public feed:

```powershell
curl -s http://localhost:8000/api/v1/posts | python -c "import sys,json; d=json.load(sys.stdin); print(f'Posts: {len(d[\"items\"])}')"
```

Expected: `Posts: 5`. Each title starts with `FAKE DEMO`.

Verify no private fields leak:

```powershell
# Get first post ID and check detail
$pid = (curl -s http://localhost:8000/api/v1/posts | python -c "import sys,json; print(json.load(sys.stdin)['items'][0]['id'])")
curl -s "http://localhost:8000/api/v1/posts/$pid" | python -c "import sys,json; d=json.load(sys.stdin); print('private fields absent' if 'description_private' not in d and 'raw_form_json_private' not in d else 'PRIVACY LEAK')"
```

Expected: `private fields absent`.

Login as admin to verify report queue:

```powershell
curl -s -X POST http://localhost:8000/api/v1/auth/login ^
  -H "Content-Type: application/json" ^
  -d "{\"email\": \"demo-admin@example.com\", \"password\": \"DemoPassword123!\"}"
# Use the returned token to check the admin report queue
```

Expected: Admin can see 1 open report.

---

## Step 5: Browser Walkthrough (Recommended Path)

Open `http://localhost:8080` in a browser.

### 5a. Public Feed (no login required)
- Navigate to the feed.
- Confirm 5 `FAKE DEMO` posts are visible.
- Use search/filter by category, type, keyword.

### 5b. Login as Lost-Item User
- Email: `demo-lost-user@example.com`
- Password: `DemoPassword123!`
- Navigate to "My Posts" and see your posts.
- Run match candidates on the lost student-card-like post.
- View the existing chat with the found-item user.

### 5c. Login as Admin
- Email: `demo-admin@example.com`
- Password: `DemoPassword123!`
- Navigate to the admin page and see the open report queue.
- Hide, restore, or dismiss the reported post.

### 5d. VI Locale Smoke
- Login as `demo-found-user@example.com` (locale=vi).
- Confirm navigation is functional in Vietnamese.

---

## Step 6: Run Browser Smoke Test

```powershell
cd frontend
node node_modules/@playwright/test/cli.js test -c playwright.compose-smoke.config.ts
```

Expected: `3 passed`.

---

## Reset Between Demo Runs

If the demo state is modified during walkthrough, reset with:

```powershell
docker compose -f infra/docker-compose.yml exec backend python scripts/demo_seed.py --reset
```

---

## Demo Credentials Reference

| Role | Email | Password | Locale |
|------|-------|----------|--------|
| Lost-item user | `demo-lost-user@example.com` | `DemoPassword123!` | EN |
| Found-item user | `demo-found-user@example.com` | `DemoPassword123!` | VI |
| Third user | `demo-third-user@example.com` | `DemoPassword123!` | EN |
| Admin | `demo-admin@example.com` | `DemoPassword123!` | EN |

---

## Limitation Notes for Demo Presenters

- Mode 1 (AI category suggestion) has a capability-gated text-AI suggest
  affordance in the create-draft form. It is hidden by default in Mode 0 and
  appears only after `/capabilities` reports `text_ai_suggest=true`.
- There is no provider/model control panel in the browser. If you demonstrate
  the local-AI flow, run with `USE_LOCAL_AI=true` and `LOCAL_AI_MODE=local_demo`,
  then use the create-draft text suggestion path or refer to
  `docs/demo/AI_MODE_DEMO_SCRIPT.md` for the API-level flow.
- The frontend runs the Vite dev server, not a hardened production build.
- If you run backend tests before a demo, reseed the database afterward.
