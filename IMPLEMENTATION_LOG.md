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
