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
- Inspect match candidates (seeded pair may already show candidates).
- Optional: publish a new post and note **H1** — one automatic post-publish
  candidate scan may fill candidates without pressing “Run candidate check”
  first. Starting a match remains **manual**. Do **not** say the system
  continuously watches or alerts on every candidate.
- View the existing chat with the found-item user.

### 5c. Privacy-safe draft resume (H2/H3)
- Start a draft: set type + category (+ optional times); enter free-text
  description/location only as demo typing (it will **not** be stored locally).
- Leave and return (or reload create-post): opt-in restore offers type/category/
  times only; free text must be re-entered.
- Reminder, if shown, is **browser/device-local**, not a server push.

### 5d. Login as Admin
- Email: `demo-admin@example.com`
- Password: `DemoPassword123!`
- Navigate to the admin page and see the open report queue.
- Hide, restore, or dismiss the reported post.

### 5e. VI Locale Smoke
- Login as `demo-found-user@example.com` (locale=vi).
- Confirm navigation is functional in Vietnamese.
- Optional (operator-gated live): reviewed text assist with a Vietnamese
  diacritics prompt was proven once as LIVE-01B — not required for core demo.

---

## Step 6: Run Browser Smoke Test

Compose-seed smoke (demo data preserved path):

```powershell
cd frontend
node node_modules/@playwright/test/cli.js test -c playwright.compose-smoke.config.ts
```

Expected: `3 passed` (compose-smoke config).

Full deterministic suite (optional; **Mode 0 backend required**):

```powershell
# See docs/runbooks/playwright-deterministic-mode0.md
# Do not reuse a USE_LOCAL_AI=true compose backend for this bar.
cd frontend
npm run e2e:deterministic
```

Opt-in live suite is **separate** (`PW_LIVE_AI=1`) and must not be mixed into
the deterministic pass claim.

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

- Mode 1 / hosted assist is capability-gated and fail-closed. Mode 0 hides
  AI affordances. Do **not** name providers in the student UI.
- Do **not** claim Gemini fallback or “Gemini is live-proven.” A temporary
  direct availability check returned HTTP 503; fallback was not live-proven.
- Uploads use a Docker named volume (single-host). Durable across normal
  container recreate under the G-PERSIST-01 corrected runbook; **not** durable
  after `docker compose down -v`.
- H1 is one post-publish scan, not continuous matching/alerts.
- H2 does not save free-text description/location or private proof in the browser.
- Full Playwright “all green” requires the Mode 0 environment
  (`docs/runbooks/playwright-deterministic-mode0.md`). Discovery counts are not
  a green suite.
- If you run backend tests before a demo, reseed the database afterward.
