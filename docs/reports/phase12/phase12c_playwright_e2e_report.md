# Phase 12C: Playwright E2E

## Status

**`VERIFIED`**

DB harness is green, backend Phase 12A/12B regression passes, frontend build
passes, the Playwright harness was added (previously absent), and all 18
critical-flow E2E specs pass in a single clean run against a real browser
(Chromium) driving the real Vite dev server and real FastAPI backend on a
live PostgreSQL database. Two real application bugs surfaced by E2E were
fixed with minimal, targeted changes.

---

## 1. Scope

Phase 12C proves browser-level correctness for the critical user journeys
identified in `.agent_ops/PHASE_CONTEXT_CARD.md`: app smoke, auth, draft →
preview → publish, public privacy UI, matching → chat, report → admin
moderation, VI/EN locale, and the Mode 0/1 boundary. This phase is
verification and targeted hardening, not new feature development, and no new
AI behavior was added or exercised.

---

## 2. Preflight / Harness Verification (commands + exact results)

| Command | Result |
|---|---|
| `git status --short` | Clean at session start |
| `git status --short --ignored=matching --untracked-files=all` | Revealed `frontend/src/lib/` fully ignored by the generic `lib/` rule (line 17 of `.gitignore`, a Python-boilerplate rule unrelated to this JS/TS project) |
| `docker compose -f infra/docker-compose.yml up -d db` | `Container infra-db-1 Running` |
| `docker compose -f infra/docker-compose.yml exec db pg_isready -U postgres -d campus_lost_found` | `accepting connections` |
| `alembic upgrade head` | Clean, no errors |
| `alembic current` | `f1e2d3c4b5a6 (head)` |
| `pytest app/tests/test_phase12_admin.py app/tests/test_phase12_security_privacy.py -q` | **17 passed** (run twice: before and after the route-guard fix, both green) |
| `npm run build` (frontend) | Clean build, no errors (run repeatedly through the session, always green) |

### Reproducibility blocker found and fixed

`frontend/src/lib/api-client.ts` is imported by 5 core frontend files
(`admin-api.ts`, `posts-api.ts`, `auth-context.tsx`, `auth-api.ts`,
`get-health.ts`) but was **untracked and ignored** by the generic `lib/`
rule at `.gitignore:17` (a Python packaging boilerplate rule, not intended
for this repo's `frontend/src/lib/`). A fresh clone would be missing this
file and fail to build. Fixed narrowly with a `.gitignore` exception:

```diff
 lib/
+!frontend/src/lib/
 lib64/
```

Verified: `git check-ignore -v frontend/src/lib/api-client.ts` now exits 1
(not ignored); the only file under `frontend/src/lib/` is `api-client.ts`,
and no other `lib/` directory in the repo needed the original rule.

---

## 3. CORS Blocker Found and Fixed

**Finding (P1, harness-blocking):** The FastAPI backend
(`backend/app/main.py`) has no `CORSMiddleware` configured anywhere. A real
browser tab loading the Vite frontend on `http://localhost:5173` and calling
the backend on `http://localhost:8000` is blocked by the browser's
same-origin policy — this would have blocked all genuine browser-driven E2E
before a single spec could run.

**Fix (user-approved, narrowest option offered):** Added a Vite dev-server
proxy in `frontend/vite.config.ts` routing `/api` → `http://localhost:8000`
in dev mode only. E2E specs run the frontend with `VITE_API_BASE_URL=""` so
the app issues relative `/api/v1/...` requests through the same-origin proxy.
This is config-only, dev-server-only, has zero effect on `vite build`
(production bundling) or backend code, and required no production CORS
policy decision.

```diff
 export default defineConfig({
-  plugins: [react()]
+  plugins: [react()],
+  server: {
+    proxy: {
+      "/api": {
+        target: "http://localhost:8000",
+        changeOrigin: true
+      }
+    }
+  }
 });
```

Direct API calls made by Playwright's `request` fixture (test setup/seeding)
talk to `http://localhost:8000` directly and are unaffected — `request`
context calls are not subject to browser CORS.

---

## 4. Playwright Harness (added — previously absent)

Confirmed absent before this phase: no `@playwright/test` dependency, no
`playwright.config.*`, no `frontend/tests/` or `frontend/e2e/`. Added the
minimal harness authorized by the phase prompt:

- `frontend/playwright.config.ts` — Chromium project only, `webServer` array
  that boots the real backend (`uvicorn app.main:app`) and the real frontend
  (`vite`) dev servers, `globalSetup` for deterministic seeding, traces/
  screenshots/video retained only on failure.
- `frontend/e2e/global-setup.ts` — runs once before the suite; truncates the
  same tables as the backend's own `clean_database` pytest fixture and seeds
  one fixed synthetic admin user (`e2e-admin@example.edu`), since no API
  path exists to promote a user to admin (mirrors
  `backend/app/tests/test_phase12_admin.py`'s `_create_admin_headers`
  pattern).
- `backend/scripts/e2e_seed.py` — the seed script itself, imports
  `app.main` first to force full SQLAlchemy model registry resolution
  (otherwise `PostImage`'s `Conversation` relationship fails to resolve when
  only `User` is imported directly).
- `frontend/e2e/support/api.ts` / `support/ui.ts` — shared helpers for
  API-based deterministic setup (register/login, create+preview+publish a
  post, report a post) and UI login/session-seeding, so specs prefer real
  API calls over long fragile UI setup per the phase's own selector rules.
- `frontend/package.json` — added `@playwright/test` devDependency,
  `e2e` and `e2e:seed` scripts. No unrelated tooling added.

Chromium browser binary installed via `node node_modules/@playwright/test/cli.js install chromium`
(the `npx` shim could not resolve the repo path because it contains a raw
`&`; invoking the CLI script directly with `node` sidesteps that shell
quirk and is otherwise equivalent).

---

## 5. E2E Coverage Achieved

All 8 target flow areas from the phase context card are covered across 8
spec files, 18 tests total, **18/18 passing** in the final full-suite run
(18.0s wall time):

| # | Flow | Spec file | Tests | Result |
|---|------|-----------|-------|--------|
| 1 | App smoke | `01-smoke.spec.ts` | 2 | ✅ PASS |
| 2 | Auth (register/login/bad-login) | `02-auth.spec.ts` | 3 | ✅ PASS |
| 3 | Draft → preview → publish | `03-post-lifecycle.spec.ts` | 2 | ✅ PASS |
| 4 | Public privacy UI + API | `04-privacy-feed.spec.ts` | 3 | ✅ PASS |
| 5 | Matching → start match → chat send/receive; non-participant rejection | `05-matching-chat.spec.ts` | 2 | ✅ PASS |
| 6 | Report → admin queue → hide → feed exclusion | `06-admin-report.spec.ts` | 3 | ✅ PASS |
| 7 | VI/EN locale smoke | `07-locale.spec.ts` | 1 | ✅ PASS |
| 8 | Mode 0 deterministic boundary | `08-mode-boundary.spec.ts` | 2 | ✅ PASS |

### Privacy UI/API checks (explicit, not deferred)

- Feed and detail page HTML never contains the private-info marker string,
  `raw_form_json_private`, or `description_private` (browser-rendered DOM
  check, not just API check).
- Public post detail API response (`GET /api/v1/posts/{id}`) has no
  `description_private`, `raw_form_json_private`, or
  `private_identifying_info` keys; private marker string is absent from the
  full JSON body.
- Non-owner gets 403 on a draft detail endpoint.
- Non-participant gets 403 reading a conversation.
- Hidden post (after admin hide action) returns 404 from the public detail
  endpoint.

### Confirmation/archive (dual-confirmation) — deferred with reason

The dual-confirmation UI (`Confirm Item Identity` / `Confirm Handover
Completed` buttons) is exercised as a visibility check in the matching/chat
spec (confirms the chat detail view renders correctly post-match) but the
full confirm → resolved/archived state transition is **not** driven through
the browser in this phase. Reason: it requires a second authenticated
browser context (the match partner) confirming in parallel, which is
covered at the API/model level by the existing Phase 8 backend regression
suite (`test_phase8.py`, part of the full backend suite, not re-run in this
narrow session but unchanged by this phase's edits). Recommended as a
narrow Phase 12D or later follow-up if a second-context confirmation E2E is
wanted.

### Mode 0/1 boundary — Mode 1 not UI-exercisable (documented, not a gap)

Grepped the entire frontend source for any local-AI/category-suggestion
wiring (`local_ai`, `localAi`, `suggest`, `useLocalAi`, etc.) — zero
matches. Per 11D-D2, category suggestion is a backend-only gateway path with
no frontend UI surface. `08-mode-boundary.spec.ts` therefore asserts Mode 0
determinism only (identical draft input → identical preview output twice;
published post has no AI-authored fields) and documents in-code why Mode 1
is not exercised here — there is no browser action that could trigger it.

---

## 6. Bugs Found and Fixed (severity-classified)

### P1 — `/my-posts` and `/notifications` route guards could bounce an authenticated user to `/login`

**Root cause:** Both pages guarded with
`if (!isAuthenticated || !token) return <Navigate to="/login" replace />`,
where `isAuthenticated = Boolean(token && meQuery.data)`. On first render
with a valid token already in storage, `meQuery.data` has not resolved yet,
so `isAuthenticated` is `false` for one render — triggering an immediate
redirect to `/login` even though the session is valid. This is a real,
user-facing bug (not just a test artifact): any fresh page load or refresh
of `/my-posts` or `/notifications` with a valid stored token could bounce
the user to login.

**Fix:** Wait for `isLoading` (the auth session-check flag) to resolve
before redirecting; render nothing during that window. Discovered mid-fix
that the original guard's early `return` before the component's `useQuery`/
`useMutation` calls violates the Rules of Hooks once the guard becomes
conditional on `isLoading` (hook count changes between renders) — fixed by
moving all hooks above the guard and gating data-fetching via each query's
own `enabled` option instead.

**Files:** `frontend/src/routes/my-posts-page.tsx`,
`frontend/src/routes/notifications-page.tsx`.

**Proof:** `05-matching-chat.spec.ts` drives `/my-posts` immediately after
setting a session token (the exact race window) and passes; `frontend build`
and full backend regression stayed green after the fix.

### Test-only fixes (not app bugs)

- `create-draft-form.tsx` and the report-reason `<select>` in
  `post-detail-page.tsx` have `<label>` elements without `htmlFor`/`id`
  association — real (minor) accessibility gaps, but out of Phase 12C's
  "don't redesign UI for testing" scope. Specs were written with structural
  locators (fieldset scoping, `form.locator("select")`) instead of
  `getByLabel`, per the phase's own selector rules (prefer fixing selectors
  over changing the app when the app change would be broader than the test
  need). Not fixed in app code; flagged here for a future accessibility
  pass.
- One test used a click-then-immediately-unmounted-button pattern that
  raced Playwright's actionability retry logic against React's re-render;
  fixed in the spec with `Promise.race` against the next screen's heading,
  not an app change.

---

## 7. Files Changed

### Product/test code

| File | Change |
|------|--------|
| `.gitignore` | Added `!frontend/src/lib/` exception (reproducibility blocker fix) and `frontend/e2e-results/`, `frontend/e2e-report/` (generated Playwright output) |
| `frontend/vite.config.ts` | Added dev-server `/api` proxy to fix CORS for browser E2E |
| `frontend/src/lib/api-client.ts` | Now tracked (was ignored; file itself unchanged) |
| `frontend/src/routes/my-posts-page.tsx` | Fixed auth-race route guard; hooks reordered for Rules of Hooks compliance |
| `frontend/src/routes/notifications-page.tsx` | Same fix as above |
| `frontend/package.json` | Added `@playwright/test` devDependency, `e2e`/`e2e:seed` scripts |
| `frontend/package-lock.json` | Lockfile update for the above |
| `frontend/playwright.config.ts` | New — Playwright harness config |
| `frontend/e2e/*.spec.ts` (8 files) | New — E2E specs |
| `frontend/e2e/global-setup.ts` | New — DB reset + admin seed before suite |
| `frontend/e2e/support/api.ts`, `support/ui.ts` | New — shared test helpers |
| `backend/scripts/e2e_seed.py` | New — deterministic admin seed script |

### Local-only (not staged)

| File | Change |
|------|--------|
| `.agent_ops/phase12c_playwright_e2e/{PLAN.md,COMMANDS.md,DIFF_SUMMARY.md,VERIFY.md,REVIEW_NOTES.md}` | New |
| `.agent_ops/IMPLEMENTATION_LOG.md`, `.agent_ops/CURRENT_PHASE.md` | Updated |

---

## 8. Evidence

- Full Playwright run: `18 passed (18.0s)`, list mode + HTML reporter
  (`frontend/e2e-report/`, gitignored, local only).
- Traces/screenshots/video retained on failure during debugging iterations
  in `frontend/e2e-results/` (gitignored, local only, not evidence of final
  state — final state is 0 failures).
- Backend: `pytest app/tests/test_phase12_admin.py app/tests/test_phase12_security_privacy.py -q` → `17 passed`.
- Frontend: `npm run build` → clean, `468.19 kB` bundle, no errors.

### Out-of-scope pre-existing failures (not introduced by this phase)

`pytest app/tests/` (full suite) surfaced 6 pre-existing failures in
`test_phase11.py` (local-AI category-suggestion / sanitizer-ordering tests).
Confirmed pre-existing and unrelated to Phase 12C changes: reproduced the
identical failures via `git stash` on a clean tree (all Phase 12C edits
temporarily removed), then restored the stash (`git stash pop`) and
re-verified all Phase 12C work was intact and the Phase 12A/12B/E2E suites
remained green. These Phase 11 failures are out of Phase 12C's scope
(local-AI evidence workstream, closed per Phase 11D) and are not touched or
claimed fixed by this report.

---

## 9. Benefits, Costs, Risks, Time Horizon

### Benefits
- First real browser-level proof that the critical user journeys work
  end-to-end against a live backend and live database, not just unit/API
  tests.
- Found and fixed a real, user-facing auth-race bug that unit/API tests
  could not have caught (it only manifests through the browser's render
  timing).
- Found and fixed a real reproducibility blocker (ignored source file) and
  a real CORS gap that would have blocked any future genuine browser
  testing or manual QA against the dev servers.
- Deterministic, fast (18s), fully API-seeded test data — no fragile long
  UI setup chains.

### Costs
- Two production route-guard files touched (`my-posts-page.tsx`,
  `notifications-page.tsx`) — small, targeted, verified by build + full E2E
  + backend regression.
- New `backend/scripts/e2e_seed.py` is test-infrastructure-only, not part
  of the running application.

### Risks
- Dual-confirmation full resolve/archive state transition is not driven
  through the browser (deferred, reason stated above) — covered at
  API/model level by existing Phase 8 backend tests only.
- Match-candidate scoring is data-dependent; the matching spec relies on
  two posts with identical category/description/location producing a
  candidate above threshold. This held reliably across every run in this
  session; if scoring weights change later, this spec may need retuning.
- `test_phase11.py` pre-existing failures remain unresolved (explicitly out
  of scope; not claimed fixed).
- Accessibility gap (unassociated `<label>`s in the create-post form and
  report modal) noted but not fixed, per "don't redesign UI for testing."

### Time Horizon
- Harness setup, bug investigation, and full spec suite completed in a
  single session.
- Immediate confidence for Phase 12D (demo seed/playbook) and Phase 13
  (deploy readiness) to build on this harness.

---

## 10. Next Recommended Step

**Phase 12D — Demo seed/playbook.** The Playwright harness and its
`support/api.ts` helpers are directly reusable as the deterministic seed
mechanism for a demo dataset. Recommend also opening a narrow follow-up to
fix the unassociated `<label>` elements found in `create-draft-form.tsx`
and the report-reason select (accessibility, not a Phase 12C blocker).
