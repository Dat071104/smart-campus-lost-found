# Phase 13T — Text-AI no-photo fill (single-shot)

## Goal

With AI on and no photo attached (state c from `DECISION_LOG.md` DEC-0009),
let the user's free-text description yield a single-shot suggestion for
`category` + `description`, reusing the existing, already-safe text category
gateway (`local_ai_category_gateway.py`). Fields stay editable; Mode 0
(`USE_LOCAL_AI=false`) must remain fully unaffected.

## What shipped

### Backend

- `backend/app/schemas/text_ai.py` — `TextSuggestionRequest` (description
  in), `TextSuggestionResponse` (mirrors `VisionSuggestionResponse`'s shape:
  `ok`, `category`, `description`, `source: ai|fallback|disabled`, `reason`,
  `latency_ms`).
- `backend/app/api/routes/text_ai.py` — `POST /api/v1/text-ai/suggest`
  (auth required). Mirrors the `vision.py` route's control flow:
  1. `USE_LOCAL_AI=false` or `local_ai_mode=="disabled"` → return
     `source="disabled"` immediately, no gateway call.
  2. `sanitize_text(description)` runs first — the sanitizer is the sole PII
     authority (unchanged, not touched this phase).
  3. If the sanitized text is empty or `contains_raw_pii` still flags it
     (defense in depth — should not normally trigger since the sanitizer
     already masked it), fail closed: blank response, `reason:
     fallback_pii_detected`, gateway never called.
  4. Otherwise call the existing `suggest_category_ai` (unmodified) with the
     *sanitized* text for the category suggestion only.
  5. Any endpoint-level exception fails closed (`fallback_endpoint_error`).
- Registered in `backend/app/api/router.py` (both the bare and
  `/api/v1`-versioned routers), alongside `vision.router`.
- `backend/app/tests/test_phase13t_text_ai_fill.py` — 8 tests: disabled
  source, happy path, PII-bearing input masked-before-model-call +
  never-leaked, a defense-in-depth test that monkeypatches the sanitizer to a
  no-op to prove the inner `contains_raw_pii` guard in
  `suggest_category_ai` still fails closed on its own, model/endpoint error
  fallback, partial extraction (category fails but description still
  returned), auth-required, and a response-shape test proving
  `private_identifying_info` is never a key in the response.

### Honest design call: what "description suggestion" actually is

There is no separate model path that rewrites or summarizes the
description — only `suggest_category_ai` exists, and it returns a category,
nothing else. So the "description" field in the response is **the user's
own text, sanitized** (PII-masked), echoed back. This is not the model
authoring anything; it's surfaced so the user can see, before publishing,
exactly what the sanitizer will do to their text — and catch any PII the
sanitizer missed. The response's `reason` field says
`ok_description_is_sanitized_input` specifically so this is never confused
with model-authored text, per the brief's instruction to say so plainly
rather than imply AI wrote it.

If `suggest_category_ai` fails for any parse/timeout/model reason other than
PII, the sanitized description is still returned (partial success — see
Audit Gate). If PII is detected, the description is blanked along with the
category, since the PII guard is describing the whole text, not just the
category-relevant part.

### Frontend

- `frontend/src/features/posts/api/posts-api.ts` — added
  `TextSuggestionResponse` type + `suggestFromText(description, authToken)`.
- `frontend/src/features/posts/components/create-draft-form.tsx` — Step 2
  (description) now shows a "✨ Suggest from description" button directly
  under the description textarea, **only when no image is currently
  attached** (`!selectedImage` — i.e., state c). Clicking it:
  - Calls the new endpoint.
  - `source: "disabled"` → silently no-ops (no badge, no error — Mode 0 must
    look untouched).
  - `!ok` → shows a small red "could not get a suggestion" note; form
    unaffected.
  - `ok` → `setValue`s `category` (if returned) and `description` (if
    returned) as **editable** react-hook-form fields, and shows an "AI
    suggested — please check" badge. Editing the description afterward
    clears the badge/error/empty state back to idle.
  - Empty description → a small note asking the user to write something
    first; no call is made.
- i18n: `createPost.step2.textAi.{suggestButton,loading,badge,disabledNote,
  emptyNote,errorNote}` added to both `en/common.json` and `vi/common.json`.

### E2E

- `frontend/e2e/11-text-ai-fill.spec.ts` — 3 tests:
  1. Mode 0 (this environment's actual default, `USE_LOCAL_AI=false`): the
     button is visible, clicking it produces **no** badge and the typed
     description is unchanged — proving the manual-form path is untouched
     and no AI badge ever leaks into Mode 0's UI. Continues through preview
     to step 3 to confirm the normal flow still works end-to-end.
  2. Once a photo is fully attached (drawn-redaction → apply → confirm, the
     real `ImageRedactionEditor` flow), the suggest button disappears —
     proving state (c) is strictly photo-less.
  3. A direct API assertion that the running environment's default really is
     `source: "disabled"` with no fabricated fields — the ground truth this
     whole spec's Mode-0 assumption rests on.
- `frontend/e2e/support/fixtures/sample.png` — tiny synthetic PNG fixture
  added for the photo-attach test.

## Commands

```
docker compose -f infra/docker-compose.yml exec backend python -m pytest \
  app/tests/test_phase12_admin.py app/tests/test_phase12_security_privacy.py \
  app/tests/test_local_ai_category_gateway.py -q
# green base: 28 passed

docker cp backend/app/schemas/text_ai.py infra-backend-1:/app/app/schemas/text_ai.py
docker cp backend/app/api/routes/text_ai.py infra-backend-1:/app/app/api/routes/text_ai.py
docker cp backend/app/api/router.py infra-backend-1:/app/app/api/router.py
docker cp backend/app/tests/test_phase13t_text_ai_fill.py infra-backend-1:/app/app/tests/test_phase13t_text_ai_fill.py

docker compose -f infra/docker-compose.yml exec backend python -m pytest \
  app/tests/test_phase13t_text_ai_fill.py -q
# 8 passed

docker compose -f infra/docker-compose.yml exec backend python -m pytest app/tests/ -q \
  --ignore=app/tests/test_ocr_gateway.py \
  --ignore=app/tests/test_phase11c_training_prep.py \
  --ignore=app/tests/test_phase9.py
# all green (the 3 ignored files fail for pre-existing, unrelated,
# container-filesystem reasons — see Honest limitations)

# uvicorn does not hot-reload; the container's process had the old router
# baked into its import, so the new route 404'd until restarted:
docker compose -f infra/docker-compose.yml restart backend
docker compose -f infra/docker-compose.yml exec backend pip install --no-cache-dir "pytest>=8.3,<9.0" -q

docker cp frontend/src/features/posts/components/create-draft-form.tsx infra-frontend-1:/app/src/features/posts/components/create-draft-form.tsx
docker cp frontend/src/features/posts/api/posts-api.ts infra-frontend-1:/app/src/features/posts/api/posts-api.ts
docker cp frontend/src/i18n/locales/en/common.json infra-frontend-1:/app/src/i18n/locales/en/common.json
docker cp frontend/src/i18n/locales/vi/common.json infra-frontend-1:/app/src/i18n/locales/vi/common.json
# vite dev server (running inside the container) picks up the filesystem
# write and HMRs — no container restart needed for frontend

cd frontend && npm run build
# clean build

node ./node_modules/@playwright/test/cli.js test e2e/11-text-ai-fill.spec.ts --reporter=list
# 3 passed

node ./node_modules/@playwright/test/cli.js test --reporter=list
# 22 passed, 6 failed — all 6 failures are in 09-compose-smoke.spec.ts and
# 10-chat-realtime.spec.ts, both untouched by this phase, both failing
# because they depend on demo_seed.py / prior 13S-C match+conversation seed
# state that is not present in this DB right now (see Honest limitations)
```

## Test Gate

| Check | Result |
| --- | --- |
| Green-base regression (step 1) | 28 passed (`test_phase12_admin.py` + `test_phase12_security_privacy.py` + `test_local_ai_category_gateway.py`) |
| New backend text-AI tests | 8 passed (disabled, happy path, PII masked+never-leaked, defense-in-depth PII guard, model/endpoint error fallback, partial extraction, auth-required, no-private-field-leak) |
| Full backend suite | All green except 3 pre-existing, unrelated, environment-only failures (git-root path lookup, Tesseract binary absence, a training-template path check — none touch posts/vision/matching/text_ai) |
| `npm run build` | Clean |
| Playwright: new spec | 3 passed (Mode 0 no-badge path, photo-attached hides button, direct API disabled-source assertion) |
| Playwright: full suite | 22 passed; 6 pre-existing failures in specs this phase never touched (`09-compose-smoke.spec.ts`, `10-chat-realtime.spec.ts`), caused by missing demo-seed/match-seed state, not by this phase's changes |
| `alembic current` | `f1e2d3c4b5a6 (head)` — unchanged |
| Sanitizer untouched | `git diff backend/app/services/sanitizer.py` → empty |
| Reseed 12D after pytest | see VERIFY.md |

## Audit Gate

| Check | Evidence |
| --- | --- |
| Mode 0 intact | `USE_LOCAL_AI=false` (this environment's actual default) → `source:"disabled"`, no gateway call, no badge, manual form unaffected (backend test + E2E) |
| Sanitizer is sole PII authority | `sanitize_text` runs before any model call; `contains_raw_pii` re-checked as defense in depth; raw-PII text never reaches the model or the response (test: phone number masked before the mocked gateway call, and never appears in the JSON body) |
| No `private_identifying_info` autofill | inspected `create-draft-form.tsx` — `setValue` only ever targets `category`/`description`; test asserts the response has no such key at all |
| No fabrication | Only `category` (from the existing, unmodified gateway) and `description` (the user's own sanitized text) are suggested; no location/time invented anywhere in the endpoint or the form wiring |
| Partial = success | test: category suggestion fails (`fallback_malformed_output`) but the sanitized description is still returned with `ok:true` |
| Failure → blank, no crash, publish not blocked | test: gateway raises `RuntimeError` → endpoint catches, returns blank `fallback_endpoint_error`, no 500 |
| No schema/migration/API-contract regression | `alembic current` unchanged; `posts.py` untouched; this is a new, additive, stateless endpoint |
| Fields stay editable + preview→confirm→publish unchanged | E2E test 1 runs the full form through to step 3 after clicking Suggest |
| i18n complete | `createPost.step2.textAi.*` added to both `en` and `vi` |
| Repo hygiene | see git status below; nothing in `.agent_ops/` staged |

## Honest limitations

- **No separate description-generation model path exists.** The
  "description" suggestion is the user's own sanitized text, not
  AI-authored prose. This is stated plainly in the endpoint's `reason` field
  and in this report, per the brief's explicit instruction not to imply the
  model wrote it.
- **This deployment's actual `USE_LOCAL_AI` is `false`** (no override found
  in `docker-compose.yml` or `backend/.env*`), so the "AI on" happy path
  (`source: "ai"`) is only exercised via mocked backend unit tests
  (`monkeypatch` on `suggest_category_ai`), not against a live Ollama
  instance in this session. This mirrors exactly how `test_vision_route.py`
  already tests the vision endpoint's AI-on path — mocking, not a live
  model — so it's consistent with the codebase's existing test strategy,
  not a shortcut invented for this phase.
- **6 pre-existing Playwright failures, unrelated to this phase**, surfaced
  when running the full suite: `09-compose-smoke.spec.ts` (needs
  `demo_seed.py`'s fixed dataset — `demo-lost-user@example.com`,
  `demo-admin@example.com`, "FAKE DEMO" posts) and `10-chat-realtime.spec.ts`
  (needs a pre-existing match+conversation from the 13S-C phase's own seed
  flow). Root-caused, not just observed: `frontend/e2e/global-setup.ts` runs
  `backend/scripts/e2e_seed.py` (via the local `.venv`, independently of the
  Docker backend) before every Playwright invocation, and that script resets
  the DB down to a single `e2e-admin@example.edu` user — wiping out
  whatever `demo_seed.py` had populated. So `09-compose-smoke.spec.ts` and
  the suite's own `global-setup.ts` are mutually incompatible: running the
  full suite always destroys the demo dataset the smoke spec depends on,
  regardless of what reseeding happened beforehand. Confirmed this is
  pre-existing and untouched by this phase: `git diff --stat` is empty for
  both spec files and for `global-setup.ts`; neither was created nor
  modified this session. Not fixed here — resolving it means changing
  either the global setup's seed strategy or the smoke spec's fixture
  strategy, which is outside a "text-AI no-photo fill" phase's scope.
- **Backend container does not hot-reload** (`uvicorn` without `--reload`);
  a new router file requires a container restart to become live, which also
  drops the ad hoc `pytest` install (documented previously in the 13S-B
  session's `REVIEW_NOTES.md` as a latent rough edge — recurred here,
  same root cause, same fix, still not addressed at the Dockerfile level
  since that's out of this phase's scope).
- **3 pre-existing backend test failures** when running the entire
  `app/tests/` directory, unrelated to `text_ai`/`posts`/`vision`:
  `test_ocr_gateway.py::test_tesseract_client_reports_unavailable_on_missing_binary`
  (needs the real Tesseract binary absent in this container),
  `test_phase11c_training_prep.py::test_trl_template_output_dir_is_placeholder`,
  and `test_phase9.py::test_upload_directory_is_gitignored` (walks up
  `Path(__file__).resolve().parents` looking for a `.git` directory, which
  doesn't exist inside the container's `docker cp`-populated filesystem).
  All three are filesystem/binary-presence checks orthogonal to this
  phase's code.

## Next step

13W (webcam capture + laptop-responsive), the last item in the mentor's
13S/13T/13W parallel-streams list.
