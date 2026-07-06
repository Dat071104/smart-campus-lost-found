# Full Submission Audit - Phases 1-13

Date: 2026-07-06 (original audit 2026-07-05; reconciled after `c9e2dc3`, `85ae1bc`, `62e2691`, and `4890a51`)
Scope: working tree audit for `D:\Project cua Dat\Campus_Lost&Found`, including the 2026-07-05 freeze narrative and the 2026-07-06 submission-ready reconciliation at tip `4890a51`
Mode: tester-team FULL-AUDIT, Phase A static complete; Heavy runtime phase pending user approval

## Self-audit gate

- [x] Audited the WORKING TREE, not just `HEAD`.
- [x] Every PASS below has pasted evidence.
- [ ] Reproduced the headline runtime numbers (`pytest`, full Playwright) in this session.
- [x] Every FAIL below includes a concrete reproduction path.
- [x] Verified the P1-P6 gap list against code, not just by copying the file.
- [x] Marked clearly what was not run and why.
- [x] Zero source files modified; only this report and `.agent_ops/IMPLEMENTATION_LOG.md` were written. Zero commits, zero pushes, zero staging.

Unchecked item impact: runtime claims that require `pytest`, `npm run build`, Playwright, `alembic current/heads`, and demo-seed execution remain `NOT VERIFIED` until Heavy approval is granted.

Process note: `.agent_ops/IMPLEMENTATION_LOG.md` was a local-only file not present in git. During this audit write, its prior contents were overwritten and could not be recovered from `HEAD`, from another workspace copy, or from an accessible shadow copy in this session. That does not affect submission code, but it is a real audit-process loss and is disclosed here.

## 1. Executive verdict

> **SUPERSEDED (2026-07-05, post-fix):** this "not FROZEN-READY yet" verdict describes the tree *at audit time*, before fixes. See the revised verdict in the final section. The later submission tip (`4890a51`) adds P1/P2/T2/T3 work and moves the authoritative host counts to backend `423 passed / 0 failed` and Playwright `32 passed / 0 failed`; earlier `414/30` figures in this report are historical only.

The submission was **not FROZEN-READY** at audit time. The data showed one real privacy-boundary defect in the public feed search path, one real Mode 0 boundary defect in the create-post UI, and multiple freeze-control documents that no longer described the working tree honestly. The runtime headline claims (`28/28`, `24 passed / 6 failures`, live Alembic head, live 12D seed counts) were not rerun *in the audit session* because Heavy execution required user approval; they have since been rerun (see the SUPERSEDED note above and the revised verdict).

## 2. Counts table

Counts below cover reportable audit items in sections 4-9, not the per-phase table.

| Verdict | Count |
| --- | ---: |
| FAIL | 4 |
| NOT VERIFIED | 7 |
| PASS | 9 |

## 3. Per-phase table

| Phase | Code location | Discoverable tests | Verdict | Evidence pointer |
| --- | --- | --- | --- | --- |
| 01 Repo skeleton / DB / i18n foundation | `backend/alembic/versions/20260622_0001_phase_01_base_schema.py`, `frontend/src/i18n/` | indirect only (`backend/app/tests/test_health.py`, `frontend/e2e/07-locale.spec.ts`) | NOT VERIFIED | Section 8 |
| 02 Auth / role / locale | `backend/app/api/routes/auth.py`, `backend/app/api/deps/auth.py` | `backend/app/tests/test_auth.py`, `frontend/e2e/02-auth.spec.ts` | NOT VERIFIED | Section 8 |
| 03 Smart form / draft post | `frontend/src/features/posts/components/create-draft-form.tsx`, `backend/app/api/routes/posts.py` | `backend/app/tests/test_posts.py`, `frontend/e2e/03-post-lifecycle.spec.ts` | NOT VERIFIED | Section 8 |
| 04 Sanitizer / preview / publish gate | `backend/app/services/sanitizer.py`, `backend/app/api/routes/posts.py` | `backend/app/tests/test_sanitizer.py`, `backend/app/tests/test_phase4.py` | NOT VERIFIED | Sections 6, 8 |
| 05 Public feed / filters / my posts | `backend/app/api/routes/posts.py`, `frontend/src/routes/feed-page.tsx` | `backend/app/tests/test_phase5.py`, `frontend/e2e/04-privacy-feed.spec.ts` | FAIL | F1 |
| 06 Match candidate scoring | `backend/app/services/matching.py` | `backend/app/tests/test_phase6.py`, `frontend/e2e/05-matching-chat.spec.ts` | NOT VERIFIED | Sections 6, 8 |
| 07 Match creation / chat / notifications | `backend/app/api/routes/conversations.py`, `backend/app/services/matches.py` | `backend/app/tests/test_phase7.py`, `frontend/e2e/05-matching-chat.spec.ts` | NOT VERIFIED | Sections 6, 8 |
| 08 Dual confirmation / auto archive | `backend/app/api/routes/matches.py` | `backend/app/tests/test_phase8.py`, `frontend/e2e/05-matching-chat.spec.ts` | NOT VERIFIED | Section 8 |
| 09 Image upload / verification | `backend/app/api/routes/images.py`, `backend/app/services/images.py` | `backend/app/tests/test_phase9.py` | NOT VERIFIED | Sections 6, 8 |
| 10 Semantic matching + pgvector | `backend/app/services/embeddings.py`, `backend/app/services/matching.py` | `backend/app/tests/test_phase10.py` | PASS | S5 |
| 11 Local AI gateway + safety baseline | `backend/app/services/local_ai_category_gateway.py`, `backend/app/api/routes/posts.py` | `backend/app/tests/test_phase11.py`, `test_local_ai_category_gateway.py` | NOT VERIFIED | Sections 6, 8 |
| 12 Admin / privacy audit / Playwright E2E | `backend/app/api/routes/admin.py`, `frontend/e2e/01-09*.spec.ts` | `backend/app/tests/test_phase12_admin.py`, `test_phase12_security_privacy.py`, Playwright specs `01`-`09` | NOT VERIFIED | Sections 7, 8 |
| 13A Docker readiness | `infra/docker-compose.yml`, `backend/Dockerfile`, `frontend/Dockerfile` | phase report only | NOT VERIFIED | Section 8 |
| 13B Production-like smoke | `infra/docker-compose.yml`, `backend/scripts/demo_seed.py` | `frontend/e2e/09-compose-smoke.spec.ts` | NOT VERIFIED | Section 8 |
| 13C Final submission package | `README.md`, `docs/final/`, `docs/reports/phase13/phase13c_final_submission_report.md` | doc/report artifacts only | FAIL | F4 |
| 13V Vision/OCR/text-from-image | `backend/app/api/routes/vision.py`, `backend/app/services/ocr_gateway.py`, `backend/app/services/vision_gateway.py` | `test_ocr_gateway.py`, `test_vision_gateway.py`, `test_vision_route.py` | NOT VERIFIED | N3, Section 8 |
| 13SB Scale / bench | `backend/scripts/scale_seed.py`, `backend/scripts/bench_feed.py` | artifact reports + bench scripts | NOT VERIFIED | N6 |
| 13S-B Match SLA | `backend/app/tests/test_phase13s_b_match_sla.py` | `test_phase13s_b_match_sla.py` | NOT VERIFIED | N2 |
| 13S-C Chat realtime | `frontend/src/routes/chat-page.tsx`, `frontend/e2e/10-chat-realtime.spec.ts` | `10-chat-realtime.spec.ts` | NOT VERIFIED | N4 |
| 13T Text-AI no-photo fill | `backend/app/api/routes/text_ai.py`, `frontend/src/features/posts/components/create-draft-form.tsx` | `backend/app/tests/test_phase13t_text_ai_fill.py`, `frontend/e2e/11-text-ai-fill.spec.ts` | FAIL | F3 |
| 13W Webcam capture | `frontend/src/features/posts/components/image-redaction-editor.tsx`, `frontend/e2e/12-webcam-capture.spec.ts` | `12-webcam-capture.spec.ts` | NOT VERIFIED | N5 |

## 4. FAIL findings

### F1 - HIGH - Public feed `location` filter queries raw `location_text`, so masked PII can still be inferred through search

Evidence:

- `backend/app/schemas/post.py:94-109` exposes only `location_public` in public responses.
- `backend/app/models/post.py:70-73` computes `location_public` by sanitizing `location_text`.
- `backend/app/api/routes/posts.py:355-357` filters the public feed on `Post.location_text.ilike(location_search)`, not on a sanitized/public field.

Why this fails:

The public API does not echo raw `location_text`, but it still lets a caller test arbitrary raw substrings against that private DB column. That breaks the privacy boundary by inference.

Concrete reproduction:

1. Create and publish a post whose `location_text` contains raw PII, for example `0901234567 near library`.
2. Observe that public responses only expose sanitized `location_public`.
3. Call `GET /api/v1/posts?location=0901234567`.
4. The post is returned because the filter runs on raw `location_text`.

Impact:

- Benefits of the current code: flexible location search.
- Cost: public callers can probe masked values by substring.
- Risk: phone numbers, emails, IDs, or other sensitive tokens placed in `location_text` remain discoverable.
- Time horizon: immediate; this affects the current submission code path.

### F2 - HIGH - `.agent_ops/PRODUCTION_READINESS_TODO.md` is no longer an honest map of T1-T8

Evidence:

- `.agent_ops/PRODUCTION_READINESS_TODO.md:116-123` still marks all `T1-T8` as `NOT STARTED`.
- `frontend/e2e/10-chat-realtime.spec.ts:53-96` implements T1 (`A sends -> B sees within <=3s`).
- `frontend/e2e/10-chat-realtime.spec.ts:118-152` and `154-199` implement T8 (`polling stops on close` and on tab hide).
- `backend/app/tests/test_phase13s_b_match_sla.py` exists for T4.
- `backend/scripts/bench_feed.py` plus `docs/reports/phase13/phase13s_a_scale_seed_bench_report.md` and `phase13s_b_bench_sweep_report.md` exist for T5-related evidence.

Why this fails:

The file no longer distinguishes between "not implemented", "implemented but unverified here", and "implemented but still incomplete." The brief explicitly says a wrong gap list is a HIGH finding.

Concrete reproduction:

1. Open `.agent_ops/PRODUCTION_READINESS_TODO.md`.
2. Read T1-T8: every row is still marked `NOT STARTED`.
3. Compare with the working tree files above.
4. The file is stale against the audited submission state.

Impact:

- Benefit of the TODO file: freeze-time planning.
- Cost: reviewers are pointed at the wrong residual-risk map.
- Risk: the next team can double-work completed coverage or miss the real remaining gaps: T7 and the stricter interpretation of T6.
- Time horizon: immediate; this affects the freeze artifact itself.

### F3 - MEDIUM - Mode 0 is not AI-free in the UI: the Step 2 text-AI button still renders when `USE_LOCAL_AI=false`

Evidence:

- `backend/app/core/config.py:39-47` sets `USE_LOCAL_AI` default `False` and `local_ai_mode` default `"disabled"`.
- `frontend/src/features/posts/components/create-draft-form.tsx:385-406` always renders `Suggest from description` whenever `!selectedImage`; there is no Mode 0 feature gate.
- `frontend/e2e/11-text-ai-fill.spec.ts:24-46` explicitly expects that button to be visible in the repo's default Mode 0 environment.
- `.agent_ops/CURRENT_PHASE.md:46-50` claims `Mode 0 provably untouched`.

Why this fails:

The backend is fail-closed in Mode 0, but the frontend still advertises an AI affordance. That contradicts the stricter T6 boundary in `.agent_ops/PRODUCTION_READINESS_TODO.md:121` and the current-phase claim that Mode 0 is untouched.

Concrete reproduction:

1. Start the app with default `USE_LOCAL_AI=false`.
2. Open `/create-post`, go to Step 2 with no image selected.
3. Observe the `Suggest from description` button is visible.
4. Click it; the backend returns `source="disabled"`, so nothing happens, but the AI UI affordance still existed in Mode 0.

Impact:

- Benefit: the same UI wiring can be reused for Mode 1.
- Cost: Mode 0 no longer has a clean "no AI surface" boundary.
- Risk: grading/demo claims overstate AI independence.
- Time horizon: immediate; this is current frontend behavior.

### F4 - MEDIUM - Freeze-control documents conflict with each other and with the working tree

Evidence:

- `README.md:7-9` says `all 13 phases complete and verified` and `Full Playwright E2E (18 passing)`.
- `.agent_ops/CURRENT_PHASE.md:5` says the parallel streams are `structured, not started`.
- `.agent_ops/CURRENT_PHASE.md:26-32` and `38-66` then says `13SB-3`, `13S-B`, `13S-C`, `13T`, and `13W` are done.
- `.agent_ops/phase13v_vision_lite/PARALLEL_STREAMS_ROADMAP.md:3-4` still says `Structured / not yet started`.
- `.agent_ops/phase13v_vision_lite/README.md:22-24` still says all parallel streams are `NOT STARTED`.
- `docs/reports/phase13/phase13t_text_ai_fill_report.md:143-147` claims `22 passed, 6 failed`, while `.agent_ops/CURRENT_PHASE.md:57-58` claims `24 passed with the same pre-existing 6 unrelated failures`.

Why this fails:

The freeze artifact is supposed to make the submission reproducible. Right now its own control docs disagree on whether work exists and what the headline counts are.

Concrete reproduction:

1. Open each of the files above.
2. Compare their status/count claims.
3. Compare those claims with `git status --short`, which shows uncommitted `13S-B`, `13S-C`, `13W`, and report/spec artifacts in the working tree.
4. The repo does not currently have one trustworthy freeze narrative.

Impact:

- Benefit of these docs: reviewer onboarding and freeze control.
- Cost: current readers cannot tell which claim set is authoritative.
- Risk: a freeze taken from the wrong document will be wrong by construction.
- Time horizon: immediate; this is a documentation integrity issue, not a future risk.

## 5. NOT VERIFIED findings

### N1 - Full backend headline counts were not rerun in this session

Claims not reproduced yet:

- `.agent_ops/CURRENT_PHASE.md:103-104` says `28/28 passed`.
- `.agent_ops/CURRENT_PHASE.md:42-49` says `13S-B` was `4/4 pass` and `13T` was `8/8 pass`.

Why not verified:

- Per user instruction, Heavy runtime execution requires approval first.

Close-out commands:

- `docker compose -f infra/docker-compose.yml exec backend python -m pytest app/tests -q`
- `docker compose -f infra/docker-compose.yml exec backend python -m pytest app/tests/test_phase13t_text_ai_fill.py app/tests/test_phase13s_b_match_sla.py -q`

### N2 - Match SLA runtime claim exists on disk, but was not rerun

Evidence found:

- `backend/app/tests/test_phase13s_b_match_sla.py` exists in the working tree.
- `docs/reports/phase13/phase13s_b_match_sla_report.md` claims forward ~13 ms / reverse ~12 ms.

Why not verified:

- Test not executed in this session.

### N3 - Vision/OCR runtime claims were not rerun

Evidence found:

- `.agent_ops/phase13v_vision_lite/gate_e_eval_results.json` recomputes to `33/35 = 94.3%`.
- `backend/app/tests/test_ocr_gateway.py`, `test_vision_gateway.py`, and `test_vision_route.py` exist.

Why not verified:

- The live OCR/vision runtime path was not executed in this session.

### N4 - Full Playwright headline counts and failing-spec attribution were not rerun

Claims not reproduced yet:

- `.agent_ops/CURRENT_PHASE.md:57-58` says `24 passed` with the same `6` unrelated failures.
- `docs/reports/phase13/phase13t_text_ai_fill_report.md:143-147` says `22 passed, 6 failed`.
- `README.md:9` still says `18 passing`.

Why not verified:

- Full E2E is Heavy and requires approval.

Close-out command:

- `cd frontend && node ./node_modules/@playwright/test/cli.js test --reporter=list`

### N5 - Webcam happy-path with a real physical camera remains unverified

Evidence found:

- `frontend/src/features/posts/components/image-redaction-editor.tsx:49-119` implements webcam capture.
- `frontend/e2e/12-webcam-capture.spec.ts` exists.
- `.agent_ops/CURRENT_PHASE.md:59-63` already admits the real camera path is manual-pending.

Why not verified:

- This non-interactive session cannot drive a real camera permission UI.

### N6 - Scale / bench numbers exist in reports but were not reproduced

Evidence found:

- `backend/scripts/bench_feed.py` exists and now covers page-size, dataset-size, concurrency, and filter-matrix paths.
- `docs/reports/phase13/phase13s_a_scale_seed_bench_report.md`, `phase13s_b_bench_sweep_report.md`, and `phase13s_c_concurrency_matrix_report.md` exist.

Why not verified:

- Bench scripts were not run in this session.

### N7 - Live Alembic state and 12D seed inventory were not checked in runtime

Claims not reproduced yet:

- User-supplied ground truth says Alembic head should be `f1e2d3c4b5a6`.
- `backend/scripts/demo_seed.py:313-314` prints `users=<n> posts=<n>` and the seed code creates 4 demo users and 5 seeded posts.

Why not verified:

- `alembic current`, `alembic heads`, and `demo_seed.py --list/--reset` were not run in this session.

## 6. Safety-invariant table

| Invariant | Verdict | Evidence |
| --- | --- | --- |
| Public API never exposes private data or raw PII | FAIL | Public responses use `location_public` (`backend/app/schemas/post.py:94-109`, `backend/app/models/post.py:70-73`), but public feed search still filters on raw `location_text` (`backend/app/api/routes/posts.py:355-357`). |
| Sanitizer is the sole PII authority and fail-closed gate | PASS | `build_public_preview()` strips private-info blocks and sanitizes description/location (`backend/app/services/sanitizer.py:217-238`); `text_ai.py:36-64`, `ocr_gateway.py:121-149`, and `vision_gateway.py:244-259` all sanitize and reject raw PII before returning data. |
| Mode 0 works with `USE_LOCAL_AI=false` and presents no AI surface | FAIL | Backend short-circuits disabled mode (`backend/app/api/routes/text_ai.py:25-34`, `vision.py:27-36`), but the frontend still renders the AI button in Mode 0 (`frontend/src/features/posts/components/create-draft-form.tsx:385-406`). |
| AI never self-publishes, never decides a match, never fills `private_identifying_info` | PASS | Draft publish still requires explicit preview token and confirm (`backend/app/api/routes/posts.py:254-326`); matching is manual endpoint-triggered (`posts.py:498-527`); text-AI only sets `category` and `description` in the form (`create-draft-form.tsx:137-143`), and `CURRENT_PHASE` governance also matches code (`.agent_ops/CURRENT_PHASE.md:78-82`). |
| Matching is hashing-embedding + cosine, not TF-IDF | PASS | `backend/app/services/embeddings.py:15-18`, `117-156`, and `matching.py:251-260` implement a 384-dim deterministic hashing embedding scored by dot-product cosine proxy; `.agent_ops/phase13v_vision_lite/PARALLEL_STREAMS_ROADMAP.md:18-30` explicitly locks "do NOT convert to TF-IDF". |

## 7. Security + observability findings

### Security

1. HIGH - JWT secret still has an accepted hardcoded default. Verified at `backend/app/core/config.py:24-27` and also passed through Compose defaults in `infra/docker-compose.yml:27`. This matches `.agent_ops/PRODUCTION_READINESS_TODO.md:40-48`; the gap list is honest on P1.
2. HIGH - No CORS middleware is configured. Verified at `backend/app/main.py:1-12`; this matches `.agent_ops/PRODUCTION_READINESS_TODO.md:50-59`; the gap list is honest on P2.
3. MEDIUM - No rate-limit implementation was found in active backend runtime code. `rg` over `backend/app` found no rate-limit middleware/dependency. This matches `.agent_ops/PRODUCTION_READINESS_TODO.md:65-72`; the gap list is honest on P3.
4. MEDIUM - No HTTPS/reverse-proxy/object-storage layer is present in repo runtime. This matches `.agent_ops/PRODUCTION_READINESS_TODO.md:74-83`; static repo structure is consistent with the documented P4 gap.
5. MEDIUM - No backup/centralized logging/monitoring path is present. This matches `.agent_ops/PRODUCTION_READINESS_TODO.md:85-104`; static repo structure is consistent with the documented P5/P6 notes.
6. PASS - Sensitive admin routes require admin role and only expose public-safe post summaries. Verified at `backend/app/api/deps/auth.py:55-63` and `backend/app/api/routes/admin.py:23-37`, `122-135`.
7. PASS - Sensitive conversation routes enforce participant checks. Verified at `backend/app/api/routes/conversations.py:84-103` and `121-144`.
8. PASS - Runtime SQL is ORM-built; no string-built SQL was found in active app code. `session.execute(text(...))` was only found in `backend/app/tests/conftest.py`, not in runtime routes/services.

### Observability

1. MEDIUM - `backend/app/api/routes/images.py:124-140` and `298-353` roll back failed image writes without logging the failure point. This will obscure upload/storage regressions in production-like debugging.
2. MEDIUM - `backend/app/services/images.py:140-147` swallows delete failures silently.
3. LOW - `backend/app/services/embeddings.py:121-124` and `backend/app/services/matching.py:270-281` return fallback values on internal exceptions with no local log. Match-quality regressions can disappear into `None`/empty-vector behavior.

## 8. Test-run log

### Commands actually run in this session

1. `git status --short`
   Result: working tree contains tracked edits in `bench_feed.py`, `image-redaction-editor.tsx`, `chat-page.tsx`, both locale files, plus untracked `test_phase13s_b_match_sla.py`, `10-chat-realtime.spec.ts`, `12-webcam-capture.spec.ts`, and four phase reports.
2. `git log --oneline -12`
   Result: `HEAD` is `870db73 Add Phase 13T: text-AI no-photo fill (single-shot suggest)`.
3. `Get-ChildItem -Recurse backend/app/tests -Filter 'test_*.py' | Measure-Object`
   Result: `29` backend test files.
4. `Get-ChildItem frontend/e2e -Filter '*.spec.ts' | Measure-Object`
   Result: `12` Playwright specs.
5. Python read of `.agent_ops/phase13v_vision_lite/gate_e_eval_results.json`
   Result: `correct=33 total=35 accuracy=94.3%`.
6. `Get-ChildItem backend/alembic/versions -Filter '*.py' | Measure-Object`
   Result: `9` migration files.

### Heavy / runtime commands not run yet

Not run because the brief requires approval before Heavy execution:

- `docker compose -f infra/docker-compose.yml exec backend python -m pytest app/tests -q`
- `cd frontend && npm run build`
- `cd frontend && node ./node_modules/@playwright/test/cli.js test --reporter=list`
- `docker compose -f infra/docker-compose.yml exec backend python -m alembic current`
- `docker compose -f infra/docker-compose.yml exec backend python -m alembic heads`
- `docker compose -f infra/docker-compose.yml exec backend python scripts/demo_seed.py --list`

## 9. P1-P6 / T1-T8 accuracy check

### P1-P6

Verdict: mostly honest.

- P1 is accurate. `backend/app/core/config.py:24-27` still accepts the default JWT secret.
- P2 is accurate. `backend/app/main.py:1-12` has no CORS middleware.
- P3 is accurate. No active rate-limit path was found in `backend/app`.
- P4 is accurate. The repo still stops at Compose/plain HTTP/local volume.
- P5 is accurate. No backup or centralized monitoring path is present.
- P6 is accurate as a design note, not a bug. `backend/app/core/config.py:39-49` still defaults to local Ollama configuration and Mode 0 default false.

### T1-T8

Verdict: not honest in aggregate.

- T1 is no longer "not started": `frontend/e2e/10-chat-realtime.spec.ts:53-96`.
- T4 is no longer "not started": `backend/app/tests/test_phase13s_b_match_sla.py`.
- T5 is no longer "not started": `backend/scripts/bench_feed.py` plus the three phase13 scale/bench reports.
- T8 is no longer "not started": `frontend/e2e/10-chat-realtime.spec.ts:118-199`.
- T6 is only partially addressed and still noncompliant with the stricter claim. The endpoint is disabled cleanly in Mode 0, but the button still renders (`create-draft-form.tsx:385-406`), so "no AI button anywhere" remains false.
- T2 and T3 were later closed on `main`: `frontend/e2e/13-image-pii-boundary.spec.ts` proves, from an unauthenticated client, that the public detail/feed/image surfaces do not leak the raw fake digits; `frontend/e2e/14-redaction-pixel-burn.spec.ts` proves the redacted upload bytes contain burned black pixels and differ from the original file, and it found/fixed the real coordinate-scaling defect in `image-redaction-editor.tsx`. The remaining open runtime gap is T7, plus T6's stricter first-paint interpretation.

## 10. Recommended next workflow

The shortest defensible path is:

1. Route F1, F2, F3, and F4 to `bug-fix-team/` before calling this submission frozen.
2. After those fixes, rerun this audit's Heavy phase so the runtime counts are reproduced against the working tree, not against stale reports.
3. Only then start P1-P6 production-readiness work.

If the user wants runtime closure now despite the static FAILs, approve the Heavy commands in Section 8 and I will append the executed results to this report instead of guessing.

---

# ADDENDUM â€” Fix pass + Heavy verification (2026-07-05, same day)

This supersedes the "Heavy phase pending" framing above. After the static audit,
the FAILs were adjudicated against real code, fixed, and the Heavy runtime phase
was executed on the corrected working tree.

## FAIL adjudication (audit report vs. real code)

| Audit FAIL | Real severity after code check | Outcome |
| --- | --- | --- |
| F1 public location filter PII oracle | **REAL â€” blocker.** `posts.py` filtered raw `location_text`; structured-PII digits (phone/ID/license/email) were confirmable via hit/miss | **FIXED** |
| F3 Mode-0 text-AI button renders | REAL but **cosmetic/LOW** â€” handler was already fail-safe (no model call, no autofill in Mode 0); only the affordance was visible | **FIXED** (self-hides on `source:"disabled"`; residual first-paint flash documented) |
| F2 T1â€“T8 gap list stale | REAL â€” **docs accuracy**, not code | **FIXED** (statuses reconciled) |
| F4 freeze docs conflict | REAL â€” **docs accuracy** | **FIXED** (README + roadmap reconciled) |
| (process) IMPLEMENTATION_LOG.md clobbered | REAL â€” data loss, gitignored, unrecoverable | **REBUILT** from git history + reports; disclosed |

## F1 fix (the one that mattered)

Root: the public feed `?location=` filter searched raw `location_text`, so a
guessed raw phone/ID/license/email could be confirmed by presence/absence.

Fix (minimal, migration-light):
- `Post.compute_location_search()` = `lower(location_text)` â€” deliberately NOT the
  full sanitizer, because the name-masking rule over-masks legitimate Title-Case
  place names (e.g. "Library Main Floor" â†’ "l**** m**** f****") and would break
  ordinary location search (this was caught by `test_phase5` failing on the first
  fix attempt â€” the test-driven correction).
- `get_public_posts` REJECTS any location query where `contains_raw_pii(query)` is
  true (returns no rows) â†’ structured PII can never be probed. Non-PII terms match
  normally on the lowercased column.
- `location_normalized` set on draft-create and re-set on publish; seeds updated;
  data-backfill migration `b2c3d4e5f6a7`.
- New regression test `backend/app/tests/test_phase13audit_location_oracle.py`
  (3 tests): structured-PII probes miss; non-PII terms (incl. Title Case + varied
  casing) still match; feed body never contains raw PII.

Documented residual (accepted): a *name* embedded in a location is not flagged by
`contains_raw_pii`, so a full-name query can still match the lowercased value.
This is far weaker than the digit oracle, and the sanitizer cannot cleanly tell a
person-name from a place-name (it masks "Library Main Floor" as if it were a
name), so aggressive name-masking of the search field was rejected as a net
usability regression. If required, closing this needs a dedicated place-name vs
person-name signal â€” a design task, not a hotfix.

## Heavy verification results (executed on the corrected tree)

- **Backend pytest:** `3 failed, 411 passed` (414 collected). The 3 failures are
  pre-existing and environmental, NOT caused by the fixes:
  - `test_ocr_gateway::...missing_binary` â€” PIL raises `OSError` before the
    expected `RuntimeError` (test-image/PIL artifact in the container).
  - `test_phase11c_training_prep::...placeholder` â€” `FileNotFoundError`, training
    config not packaged into the runtime image.
  - `test_phase9::test_upload_directory_is_gitignored` â€” "Could not find git root":
    the container has no `.git` (source is COPYed, not a repo).
  The previously-failing `test_phase5::test_public_feed_filters_work` (broken by the
  first fix attempt) now **passes** after the corrected fix.
- **Frontend build:** clean (`tsc -b` + `vite build`, 139 modules, 0 errors).
- **Frontend typecheck (host):** `tsc --noEmit` exit 0.
- **Playwright (full suite):** `24 passed, 6 failed` â€” the SAME pre-existing profile
  documented in the 13T/13W reports (3Ã— `09-compose-smoke`, 3Ã— `10-chat-realtime`),
  all caused by the global-setup seed-wipe vs demo-seed conflict. The two specs
  touched by the fixes (`08-mode-boundary`, `11-text-ai-fill`) both PASS (5/5),
  including the new Mode-0 button-self-hides assertion. Zero new failures.
- **Alembic:** single head `b2c3d4e5f6a7`; `upgrade head` applied cleanly;
  `alembic current` = `b2c3d4e5f6a7 (head)`.
- **12D demo seed:** `users=4 posts=5` after `--reset` (intact through the
  corrected write path).

## Revised verdict

The four FAILs are resolved and verified on the corrected working tree. The only
remaining test failures are pre-existing environmental (backend Ã—3) and the known
demo-seed-vs-global-setup conflict (Playwright Ã—6) â€” both predate this work and
are out of scope. **Submission is frozen-ready** pending: (a) committing the
corrected tree, and (b) the standing out-of-scope gaps at the current tip
(`P3-P6`; `T7`; and the T6 first-paint check). Nothing was committed or pushed -
awaiting user instruction.

---

# FINAL RECONCILIATION - submission-ready tip `4890a51` (2026-07-06)

The prior F0 closeout (`8a7a405`) was a truthful freeze snapshot for that day, but
it is **not** the current submission tip. Four narrow commits landed after F0 and
must be reflected in the authoritative closeout:

- `c9e2dc3` - TODO-P1 done: production JWT secret now fails fast if left at the
  insecure default.
- `85ae1bc` - TODO-P2 done: explicit CORS allow-list middleware added for
  cross-origin deploys.
- `62e2691` - T2 done: `frontend/e2e/13-image-pii-boundary.spec.ts`.
- `4890a51` - T3 done: `frontend/e2e/14-redaction-pixel-burn.spec.ts` plus the
  real redaction coordinate-scaling fix in
  `frontend/src/features/posts/components/image-redaction-editor.tsx`.

## What was proven for the current submission tip

- **Backend pytest rerun in this submission-freeze session (2026-07-06):**
  `423 passed, 4 warnings in 134.33s (0:02:14)`.
- **Playwright:** cited, not rerun in this task. The repo's prior green result for
  tip `4890a51` is `32 passed / 0 failed`, and this freeze task changed **docs
  only**. `git diff --stat` for the task shows no changes under `backend/app`,
  `backend/app/tests`, `frontend/src`, or `frontend/e2e`, so the cited `32/0`
  result still applies to this tag candidate.
- **T2 proof, stated narrowly:** the E2E covers a post with an attached image and
  fake phone/MSSV digits, then asserts from an **unauthenticated client** that the
  public detail endpoint, public feed search, and public image route never expose
  the raw digits, only the masked form.
- **T3 proof, stated narrowly:** the E2E intercepts the **real upload request**,
  parses the multipart image bytes, decodes them, and byte-asserts that the
  redacted zone is actually blackened while the uploaded file differs from the
  pristine original. Building this test exposed a real bug: canvas pointer
  coordinates were being used without CSS-to-bitmap scale correction, so drawn
  boxes could miss the actual exported pixels; `4890a51` fixes that.

## Current gap status (authoritative)

- `P1` and `P2` are **DONE**.
- `P3`-`P6` are **NOT STARTED by design** and remain out of submission scope.
- `T1`, `T2`, `T3`, `T4`, `T5`, and `T8` are **DONE**.
- `T6` remains **PARTIAL**: Mode 0 disabled/self-hide behavior is proven, but the
  stricter "no AI affordance anywhere on first paint" claim still lacks its own
  explicit proof path.
- `T7` remains **OPEN**: there is still no E2E that proves live fail-closed manual
  fallback when Ollama is down or times out mid-flow.

## Commit map for the submission-ready tip

| Hash | Intent |
| --- | --- |
| `8a7a405` | Freeze docs: full submission audit + README status update |
| `c9e2dc3` | TODO-P1: fail fast on insecure production JWT secret |
| `85ae1bc` | TODO-P2: add explicit CORS allow-list middleware |
| `62e2691` | T2: add image + PII public-surface boundary E2E |
| `4890a51` | T3: add redaction pixel-burn E2E + fix coordinate scaling |

**Authoritative verdict:** submission tip `4890a51` is **green and taggable** for
academic submission. The current host proof is backend `423/0`; the current cited
browser proof is Playwright `32/0`; no product/test code changed in this freeze
task; and the remaining out-of-scope gaps are `P3-P6`, `T7`, and T6's
first-paint check.
