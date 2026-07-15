# Implementation Log / Nhat ky trien khai

Append-only. Add a new entry for each meaningful task or phase.

### Date

`2026-07-14`

### Phase / Task

`ui/minimal-layout — presentation-only reset from main`

### Files Touched

- `frontend/tailwind.config.ts`
- `frontend/src/styles/index.css`
- `frontend/src/app/layout-shell.tsx`
- `frontend/src/components/language-switcher.tsx`
- `frontend/src/components/bottom-nav.tsx`
- `frontend/src/components/nav-icons.tsx`
- `frontend/src/routes/create-post-page.tsx`
- `frontend/src/routes/feed-page.tsx`
- `frontend/src/routes/my-posts-page.tsx`
- `frontend/src/features/posts/components/create-draft-form.tsx`
- `IMPLEMENTATION_LOG.md`

### What Changed

- Created `ui/minimal-layout` from `main` (`6722ab4`).
- Applied the compact layout palette, card spacing, shell, bottom navigation icons, and presentation-only framing for Feed, My Posts, and Create Draft review.
- Preserved all existing form markup, state, handlers, route targets, API calls, backend code, and AI behavior from `main`.

### Why

The prior `ui/campus-redesign` branch changed 50 files and introduced logic alongside presentation. This branch deliberately keeps the stable baseline behavior and changes visual composition only.

### Tests Run

```bash
cd frontend
npm run build
```

### Results

`PASS — TypeScript and Vite production build completed after the visual-alignment pass. Docker Compose rebuilt the frontend from this branch; backend, frontend, and database are healthy. The existing chunk-size warning remains. Deterministic and paid E2E lanes are pending.`

### Bugs Found

- `ui/campus-redesign` failed the paid `LIVE-02` validation on 2026-07-14: vision key cooldown/failure was logged, and the Feed search did not issue its expected marker query after a successful local publish, timing out after 180 seconds.

### Root Cause

`Not fully isolated. The failed redesign validation combined hosted-provider cooldown with a frontend Feed integration failure; it is not carried into this main-based branch.`

### Fix Applied

`No behavioral fix. New branch starts from main and limits the implementation to presentation-only files.`

### Git Commit

`Not committed.`

### Push Result

`Not pushed.`

### Remaining Risks

- Visual verification must confirm no layout regression at mobile and desktop widths.
- This branch intentionally does not resolve paid-provider availability; it preserves main's existing behavior.

### Next Step

`User manual test on the open local web app. If accepted, review the exact eight paths and commit only those files.`

### Date

`2026-07-14`

### Phase / Task

`ui/minimal-layout — verification rerun`

### Files Touched

- `IMPLEMENTATION_LOG.md`

### What Changed

- Ran the full currently collected Mode 0 Playwright suite and the opt-in paid D02–D08 + Admin matrix after the presentation-only commit.

### Why

`Verify the minimal UI branch against current executable evidence rather than relying on historical counts from a different branch inventory.`

### Tests Run

```bash
cd frontend
PW_REUSE_BACKEND=0 PW_REUSE_FRONTEND=0 npm run e2e:deterministic

PW_LIVE_AI=1 \
PW_LIVE_DEMO_ASSETS_DIR="D:\Project cua Dat\Image_test" \
PW_REUSE_BACKEND=1 \
PW_REUSE_FRONTEND=0 \
npm run e2e -- e2e/30-demo-matrix-live.spec.ts
```

### Results

- Mode 0 full suite: `97 passed / 2 failed / 13 skipped` (112 collected, 2.8m).
- Paid D02–D08 + Admin: `8 passed / 0 failed` (3.1m) after the operator rotated keys.
- Paid evidence: D07 returned `electronics`; D08 returned reviewable `other`; Admin lifecycle stayed human-controlled.

### Bugs Found

- Deterministic `26-draft-local-resume`: legacy free-text record remains in browser storage instead of being scrubbed on load.
- Deterministic `31-publish-preview-privacy-feed`: seeded demo data contains no student-card item for the asserted image-contract check.

### Root Cause

`Both failures are baseline main behavior/data-contract gaps exposed by the current test inventory. This branch changed only frontend presentation; neither failing code path is in the UI commit.`

### Fix Applied

`None — fixing either failure would violate this branch's presentation-only boundary.`

### Git Commit

`28bfc23 contains the UI work; verification log commit pending.`

### Push Result

`Not pushed.`

### Remaining Risks

- Do not claim a full deterministic pass for this branch.
- Paid result is a one-time, opt-in provider proof, not an availability SLA.

### Next Step

`Manual UI review in the open browser; separately route the two deterministic baseline failures to a behavior/data-fix branch if desired.`

---

## 2026-07-15 - Image selection evidence sync and regression triage

### Scope

- Synced root instructions with `.agent_ops`: this root log/AGENTS file holds stable policy; `.agent_ops/CURRENT_PHASE.md` holds dynamic branch/task truth.
- Narrow behavior: normal image selection in Smart Draft and manual flow must survive to Step 3 and reviewed publish; student-card redaction is unchanged.

### Evidence and root cause

- User screenshot shows Step 3 says `Không có ảnh (được)` after image selection, while a later My Posts attachment displays correctly.
- `ImageRedactionEditor.handleFileSelect` updates only local editor state. The form receives `selectedImage` only after a second `Dùng ảnh này` action.
- Therefore no upload request exists for the original publish. This is a pre-upload state handoff bug, not a Feed renderer or paid-provider failure.

### Claim boundary

- The existing My Posts later-attachment candidate changes that request to `scope=public` and refreshes caches, but does not cure the Step 3 omission.
- No stage, commit, merge, security-layer work, deployment, or push occurred.

---

## 2026-07-15 - Image selection continuity repair verified

### Root cause and repair

- Ordinary file and camera-frame selection previously remained inside `ImageRedactionEditor` until the optional second confirmation button was pressed. Step 3 consequently had no form-owned file and publishing sent no upload.
- Non-student-card selections now become form-owned immediately; the editor remains available for optional redaction. Student-card images still require explicit redaction and the dedicated server-redacted path.
- The later My Posts attachment path uses `scope=public` and invalidates both owner and Feed caches, so a newly attached public image appears without reload.
- Smart Draft resolves deterministic location labels from the persisted account locale, avoiding an English label while a Vietnamese locale transition completes.

### Verification

- `npm run build`: **PASS** (existing Vite chunk-size warning only).
- Focused image selection regression: **27 passed**.
- Locale-sensitive Smart Draft case: **8 repeated passes**.
- Full deterministic Playwright suite: **100 passed / 13 opt-in-live skipped / 0 failed** (113 collected, 4.1m).
- Compose rebuild plus `/health/ready`: **healthy**.
- Paid live `LIVE-03` against Compose with `D01_found_wallet_vi_photo.png.png`: **1 passed**; vision returned wallet and the photo reached Review without a second image-confirmation action.

### Release boundary

`Changes are uncommitted and unstaged. No merge, security-layer work, deploy, or push occurred. The remaining gate is the requested manual verification on the rebuilt Compose web app.`

---

## 2026-07-15 - Manual acceptance, integration, and deployment preparation

### Integration

- Manual verification was accepted by the user.
- The narrow repair was committed as `5d1ad09 fix(posts): preserve selected images through publish` on `ui/minimal-layout`.
- The complete `ui/minimal-layout` history was merged into `main` as `4ca9633 merge: ui/minimal-layout`; no merge conflict occurred.
- Local test artifacts and `.agent_ops` remain outside Git staging and commits.

### Deployment preparation

- `docker compose -f infra/docker-compose.yml config --quiet` passes.
- Current local Compose services are healthy: PostgreSQL, backend, and frontend; `/api/v1/health/ready` reports database `ok` and `http://localhost:8080` returns `200`.
- This is a verified local/demo Compose path, not a production deployment. The present compose file pins `APP_ENV=development` and `APP_DEBUG=true`; the optional Caddy proxy uses `tls internal` for local TLS.

### Release gate

Before a public deployment, select the target host/domain and provide deployment-scoped secrets out of band. Production configuration must use a non-default JWT secret, production environment settings, target origin/TLS, persistent backups/object storage, and production-appropriate rate limiting/logging. No deploy or push was performed.
