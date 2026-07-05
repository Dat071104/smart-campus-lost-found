# Phase 13W — Webcam capture + laptop-responsive

## Goal

Add a secondary "Open webcam" path to the create-post image picker, additive
to the existing file-picker path. Captures one frame via `getUserMedia`,
feeds it into the same mandatory redaction editor the file picker already
uses, and degrades cleanly (no broken UI) when permission is denied or the
browser has no camera API at all. Frontend-only — no backend, schema, API,
or AI changes.

## What shipped

### `frontend/src/features/posts/components/image-redaction-editor.tsx`

- Extended the mode union from `"select" | "redact" | "done"` to
  `"select" | "webcam" | "redact" | "done"`.
- `hasWebcamSupport` feature-detects
  `navigator.mediaDevices?.getUserMedia` at render time. When absent, the
  "Open webcam" button and its hint text are not rendered at all — the
  file `<input>` is the only thing shown, exactly as before this phase.
- `handleOpenWebcam`: calls `getUserMedia({ video: true })`, stores the
  returned `MediaStream` in a ref, switches to `"webcam"` mode, and attaches
  the stream to a `<video autoPlay playsInline muted>` element for a live
  preview. On any rejection (permission denied, no device, etc.), it stops
  any partial stream, shows a translated fallback message, and returns to
  `"select"` mode — the file picker is never affected.
- `"webcam"` mode renders the live preview plus "Capture" and "Cancel"
  buttons.
- `handleCaptureFrame`: draws the current `<video>` frame into an
  off-screen `<canvas>`, exports it as a PNG `File`
  (`webcam-capture.png`), stops the stream, and calls the exact same state
  transition `handleFileSelect` already uses
  (`setOriginalFile` + `mode="redact"`). This is the key safety property:
  there is only one path from any image source into `"redact"` mode, and
  only one path out of `"redact"`/`"done"` into `onRedactedFile` (the
  parent's `handleRedactedFile`, which sets `selectedImage`) — a captured
  frame cannot bypass the mandatory black-brush redaction step.
- `handleCancelWebcam`: stops the stream, returns to `"select"` without
  capturing.
- `stopWebcamStream()` (stops every `MediaStreamTrack`) is called from all
  four places a stream can end: capture success, cancel, permission-denied
  catch, and a `useEffect` cleanup on component unmount — so the camera
  light is never left on.
- "Retake" needs no new code: "Remove image" (pre-existing, present in
  `"redact"`/`"done"` modes) returns to `"select"`, from which "Open
  webcam" can be pressed again.

### i18n

Added `createPost.step2.webcam.*` to both `frontend/src/i18n/locales/en/common.json`
and `.../vi/common.json`: `chooserHint` ("Use your webcam or upload an
existing photo." / vi equivalent), `openButton` ("📷 Open webcam"),
`cancel`, `capture`, `retake`, `permissionDenied` /
`unavailableNote` ("Camera unavailable — you can still upload a photo.").

### E2E: `frontend/e2e/12-webcam-capture.spec.ts` (new, 2 tests)

Both are CI-provable without a physical camera, using
`page.addInitScript` to override `navigator.mediaDevices` before the page
loads:

1. **Permission denied**: `getUserMedia` rejects with a
   `NotAllowedError`. Asserts the "Open webcam" button is visible, clicking
   it shows the "Camera unavailable" fallback text, and the file `<input>`
   remains enabled throughout.
2. **Feature-absent**: `navigator.mediaDevices` is `undefined` (simulating
   an older browser). Asserts the "Open webcam" button is not rendered at
   all (count 0), and the file `<input>` remains enabled.

## Honest limitation: the real capture happy path is manual-pending

This host does have a physical webcam (`ACER HD User Facing`, confirmed via
`Get-PnpDevice -Class Camera`). However, this session runs through
non-interactive CLI tool calls with no way to drive a real browser's
camera-permission prompt or visually confirm a live `<video>` feed — and
headless CI has no camera hardware either, which is exactly why the task
brief called this leg out as manual-only up front. The open→capture→
redact→upload path is implemented and code-reviewed (see Design/Safety
below) but **not exercised against a real camera in this session**. It
needs a human, in an actual browser, to click "Open webcam," grant
permission, capture a frame, redact it, and confirm the resulting file
uploads — that check is still open.

## Commands

```
cd frontend
npm run build
# ✓ built in 3.31s, 139 modules, clean

docker cp frontend/src/features/posts/components/image-redaction-editor.tsx infra-frontend-1:/app/src/features/posts/components/image-redaction-editor.tsx
docker cp frontend/src/i18n/locales/en/common.json infra-frontend-1:/app/src/i18n/locales/en/common.json
docker cp frontend/src/i18n/locales/vi/common.json infra-frontend-1:/app/src/i18n/locales/vi/common.json
# vite dev server hot-reloads via file-watching; confirmed via curl grep

node ./node_modules/@playwright/test/cli.js test e2e/12-webcam-capture.spec.ts --reporter=list
# 2 passed (8.6s)

node ./node_modules/@playwright/test/cli.js test --reporter=list
# 24 passed, 6 failed (same pre-existing 6 from the 13T session, unrelated)

git diff --stat backend/
# only pre-existing bench_feed.py (13SB-3), zero files touched by 13W

docker compose -f infra/docker-compose.yml exec -T backend python -m alembic current
# f1e2d3c4b5a6 (head) — unchanged

docker compose -f infra/docker-compose.yml exec -T backend python scripts/demo_seed.py --reset
# users=4 posts=5
```

## Test Gate

| Item | Result |
| --- | --- |
| `npm run build` | Clean |
| Permission-denied fallback spec | PASS |
| Feature-absent spec | PASS |
| Full Playwright suite | 24 passed, 6 failed (pre-existing, unrelated — see Limitations) |
| `track.stop()` coverage (grep) | 4/4 exit paths confirmed |
| `git diff --stat backend/` | Empty for this session (only pre-existing 13SB-3 change present) |
| `alembic current` | Unchanged |
| 12D reseed | `users=4 posts=5` |

## Audit Gate

| Check | Result |
| --- | --- |
| Webcam is additive, file picker unchanged | PASS |
| Feature-detect hides button when unsupported | PASS |
| Permission denied → clean fallback, picker works | PASS |
| Redaction stays mandatory (no raw-frame bypass) | PASS |
| MediaStream fully stopped | PASS |
| No backend/schema/API/migration change | PASS |
| No AI call added to capture path | PASS |
| i18n complete | PASS |
| Mode 0 unaffected | PASS |
| Repo hygiene | PASS |

## Limitations

- **Manual-pending**: real open→capture→redact→upload on a physical webcam
  — not run in this session (see above). Needs a human click-through.
- **Pre-existing, unrelated**: the same 6 Playwright failures documented in
  the Phase 13T report (`09-compose-smoke.spec.ts` x3,
  `10-chat-realtime.spec.ts` x3), root-caused there to `global-setup.ts`'s
  `e2e_seed.py` wiping the DB before every suite run, which conflicts with
  `09-compose-smoke.spec.ts`'s dependency on `demo_seed.py`'s fixed
  dataset. Reconfirmed present and unchanged; not attempted to fix (out of
  scope).
- The captured PNG is always full camera resolution with no client-side
  size cap beyond what the redaction editor's own export step already
  applies (same behavior as an uploaded photo) — not a regression, just
  worth knowing if a very high-resolution webcam is used.

## Next step

This is the **last item in the mentor's 13S/13T/13W parallel-streams
list**. What remains after this phase:

- **P1–P6** production-readiness gaps (secret fail-fast, CORS, rate-limit,
  HTTPS/proxy, backup/monitoring) — `PRODUCTION_READINESS_TODO.md`, not
  started, out of submission scope.
- **T1–T8** test-coverage gaps (chat 2-way, PII-in-photo, redaction E2E,
  match SLA, scale bench, Mode-0-only, AI-fail-closed, poll-stops) —
  `PRODUCTION_READINESS_TODO.md` §4, not started.
- The manual webcam happy-path check noted above.
