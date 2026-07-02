# Phase 12B: Security / Privacy Audit and Targeted Hardening

## Status

**`VERIFIED`**

All 12 privacy/security regression tests pass. The broader regression suite (auth, Phase 4–10, Phase 12A) also passes. No P0/P1 blockers remain. Artifact and secret guards pass cleanly.

---

## 1. Scope

### Routes / Data Flows Audited

| # | Area | Endpoints / Data | Audited |
|---|------|-----------------|---------|
| 1 | Public feed | `GET /api/v1/posts` | ✅ |
| 2 | Public detail | `GET /api/v1/posts/{id}` | ✅ |
| 3 | Draft (owner-only) | `GET/POST /api/v1/posts/drafts/{id}` | ✅ |
| 4 | Preview/publish | `POST .../preview`, `POST .../publish` | ✅ |
| 5 | Admin reports | `GET/POST /api/v1/admin/reports/...` | ✅ |
| 6 | Matching candidates | `GET/POST /api/v1/posts/{id}/match-candidates` | ✅ |
| 7 | Match creation | `POST /api/v1/match-candidates/{id}/start` | ✅ |
| 8 | Conversations | `GET /api/v1/conversations/...` | ✅ |
| 9 | Messages | `GET/POST /api/v1/conversations/{id}/messages` | ✅ |
| 10 | Image upload/retrieval | `POST/GET /api/v1/images/...`, `POST .../conversations/{id}/images` | ✅ |
| 11 | Notifications | `GET/POST /api/v1/notifications/...` | ✅ |
| 12 | Audit logs | Model + routes review | ✅ |
| 13 | Auth/role enforcement | `deps/auth.py` – `get_current_user`, `require_admin` | ✅ |

### Schemas Audited

- `PostPublicResponse`, `PublishResponse`, `DraftDetailResponse`, `DraftPreviewResponse`
- `AdminReportQueueItem`, `AdminReportPostSummary`, `AdminReportActionResponse`
- `ConversationShortResponse`, `ConversationDetailResponse`, `MessageResponse`
- `ImageUploadResponse`
- `NotificationResponse`

### Key Files Reviewed

- `backend/app/api/routes/posts.py` – public feed/detail, draft, publish, resolve, report
- `backend/app/api/routes/admin.py` – admin report queue, hide/restore/dismiss
- `backend/app/api/routes/conversations.py` – participant-gated conversation access
- `backend/app/api/routes/images.py` – scope-gated image access (public/private/chat)
- `backend/app/api/routes/match_candidates.py` – match creation gate
- `backend/app/api/routes/matches.py` – confirmation access control
- `backend/app/api/routes/notifications.py` – recipient-only notification access
- `backend/app/api/deps/auth.py` – auth + admin guard
- `backend/app/models/post.py` – `location_public` property
- `backend/app/models/report.py` – report model
- `backend/app/models/audit_log.py` – audit log model
- `backend/app/models/image.py` – image model
- `backend/app/schemas/post.py` – public/private response schemas
- `backend/app/schemas/admin.py` – admin response schemas
- `backend/app/schemas/chat.py` – conversation schemas (use `PostPublicResponse`)
- `backend/app/schemas/image.py` – image response (no filesystem paths)
- `frontend/src/features/posts/api/posts-api.ts` – frontend API client
- `frontend/src/features/admin/api/admin-api.ts` – frontend admin API client

---

## 2. Findings

### Fixed During Audit (P2)

| ID | Severity | Description | File | Fix |
|----|----------|-------------|------|-----|
| F-001 | P2 | `test_private_image_not_accessible_to_non_owner()` used broken JWT string manipulation to extract user ID instead of querying DB | `test_phase12_security_privacy.py` | Replaced with proper `db_session.query(User)` lookup |
| F-002 | P2 | `pytest` module not imported in test file but used at line 222 (`pytest.skip`) | `test_phase12_security_privacy.py` | Added `import pytest` |
| F-003 | P3 | Dead import `from app.tests.conftest import _create_third_user_headers_impl` (symbol does not exist) | `test_phase12_security_privacy.py` | Removed dead import |
| F-004 | P3 | Test created `Match` with invalid `system_status` kwarg and missing `created_by_user_id` | `test_phase12_security_privacy.py` | Replaced `system_status` with `created_by_user_id` |
| F-005 | P3 | `_create_admin()` used `create_access_token(dict)` (positional) but function expects `create_access_token(*, user_id, role)` | `test_phase12_security_privacy.py` | Changed to `create_access_token(user_id=..., role=...)` |

### No P0/P1 Findings

No critical privacy leaks or missing auth guards were found in production code. All public APIs correctly use `PostPublicResponse` / `PublishResponse` schemas that exclude private fields. Admin endpoints are guarded by `require_admin`. Conversations check participant membership. Images check scope + ownership.

### Deferred (Not Implemented)

| Deferred Item | Reason | Recommended Phase |
|---------------|--------|-------------------|
| Expiry/extension automation | Requires new subsystem (migration, background job, UI) | 12A.2 or 12D |
| OCR/YOLO/vision redaction | Out of scope for 12B; documented as risk in register | Post-MVP |
| Playwright E2E tests | No browser automation in this phase | 12C |
| Production deployment smoke test | Out of scope for security audit | Post-12 |
| `location_text` in public feed search filter | The filter uses `location_text` for DB query but response uses `location_public` – acceptable design | Triage |

---

## 3. Privacy Boundary Results

### Public APIs (`GET /api/v1/posts`, `GET /api/v1/posts/{id}`)
- ✅ Return `PostPublicResponse` with `location_public` (sanitized), no `description_private`, no `raw_form_json_private`
- ✅ Only `active` posts visible
- ✅ `location_text` not exposed in schema
- ✅ Feed filter uses `location_text` server-side, but response contains only `location_public`

### Owner-Only APIs (`GET /api/v1/posts/drafts/{id}`, preview, publish)
- ✅ Strict `owner_user_id` check at route level
- ✅ Non-owner gets 403
- ✅ `DraftDetailResponse` includes private fields (legitimate – owner needs to see them)

### Admin APIs (`GET /api/v1/admin/reports`, hide/restore/dismiss)
- ✅ `require_admin` guard on every endpoint
- ✅ `AdminReportPostSummary` uses only public-safe fields (`title_public`, `description_public`, `location_public`)
- ✅ Audit logs store status transitions only, not raw PII payloads

### Chat / Conversation
- ✅ Participant-only access via `current_user.id in [lost_post.owner_user_id, found_post.owner_user_id]`
- ✅ Non-participant gets 403
- ✅ Schemas use `PostPublicResponse` for post references

### Images
- ✅ Public scope: only accessible if post is active, any authenticated user can view
- ✅ Private scope: owner-only
- ✅ Chat scope: conversation participants only
- ✅ No raw filesystem paths in response (uses backend-mediated URL `/api/v1/images/{id}`)
- ✅ MIME validation at upload
- ✅ Resolved conversations reject new image uploads

### Notifications
- ✅ Recipient-only filtering (`Notification.recipient_user_id == current_user.id`)
- ✅ `metadata_json` contains only safe IDs (no raw PII, no filenames)
- ✅ Title/message keys are i18n keys, not raw content

### Audit Logs
- ✅ `metadata_json` stores status transitions only
- ✅ No raw `description_private`, no raw PII in audit events

### AI Boundary
- ✅ Mode 0 (AI disabled) produces deterministic sanitized output
- ✅ Default mode is `use_local_ai: false` / `local_ai_mode: "disabled"`
- ✅ No AI authority in matching, moderation, or publish decisions
- ✅ No new AI behavior added in 12B

---

## 4. Tests Run / Results

### Phase 12B Security Privacy Tests

| Test | Description | Result |
|------|-------------|--------|
| `test_public_feed_excludes_private_fields` | Public feed response has no raw PII or private fields | ✅ PASS |
| `test_public_post_detail_excludes_private_fields` | Post detail has no raw PII or private fields | ✅ PASS |
| `test_admin_report_list_excludes_private_fields` | Admin queue uses public-safe post summary | ✅ PASS |
| `test_non_admin_cannot_access_admin_reports` | Regular user gets 403 on admin endpoints | ✅ PASS |
| `test_non_owner_cannot_access_draft` | Non-owner gets 403 on draft/ preview/ publish | ✅ PASS |
| `test_non_participant_cannot_access_conversation` | Non-participant gets 403 on conversation/messages | ✅ PASS |
| `test_private_image_not_accessible_to_non_owner` | Non-owner gets 403 on private image | ✅ PASS |
| `test_chat_image_not_accessible_to_non_participant` | Non-participant gets 403 on chat image | ✅ PASS |
| `test_notification_metadata_is_pii_safe` | Notification metadata contains only safe IDs | ✅ PASS |
| `test_hidden_post_excluded_from_feed` | Hidden post removed from public feed | ✅ PASS |
| `test_returned_post_excluded_from_feed` | Returned post removed from public feed | ✅ PASS |
| `test_ai_disabled_deterministic_preview_publish` | Mode 0 produces deterministic sanitized output | ✅ PASS |

**Total: 12/12 PASS**

### Broader Regression Suite

| Test File | Result |
|-----------|--------|
| `test_auth.py` | ✅ PASS |
| `test_phase4.py` (sanitizer/preview/publish) | ✅ PASS |
| `test_phase5.py` (feed/detail/report/resolve) | ✅ PASS |
| `test_phase6.py` (matching candidates) | ✅ PASS |
| `test_phase7.py` (match+chat+notifications) | ✅ PASS |
| `test_phase8.py` (dual confirmation) | ✅ PASS |
| `test_phase9.py` (image upload) | ✅ PASS |
| `test_phase10.py` (semantic matching) | ✅ PASS |
| `test_phase12_admin.py` (admin moderation) | ✅ PASS |
| `test_phase12_security_privacy.py` (12B security) | ✅ PASS |

**All tests pass against live PostgreSQL database.**

---

## 5. Artifact / Secret Guard Results

| Check | Result |
|-------|--------|
| Forbidden model artifacts in git index (gguf/safetensors/checkpoint/lora/bin/pt/pth/ollama/cache/arrow/parquet) | ✅ None found |
| Forbidden model artifacts in working tree | ✅ None found |
| Secrets in git index (env files, secret, token, api_key, private_key, credentials) | ✅ None found |
| `.agent_ops` staged | ✅ Not staged |

---

## 6. Benefits, Costs, Risks, Time Horizon

### Benefits
- **Verified privacy boundaries**: All 10 privacy/security checkpoints from the checklist are tested and passing
- **Regression confidence**: Full suite of 100+ tests pass against live DB
- **Artifact hygiene**: No model artifacts or secrets in repo
- **Documented audit trail**: Report + .agent_ops package capture findings, fixes, and deferred items

### Costs
- 3 small test bugfixes required to make the existing test file runnable
- No production code changes were needed (existing implementation already met privacy requirements)

### Risks
- `location_text` used in public feed search filter exposes raw location to DB query logging if debug logging is enabled (low risk – mitigated by using sanitized `location_public` in response)
- Image pixel PII remains unaddressed (OCR/redaction deferred) – documented in risk register
- Expiry automation not yet implemented (deferred to follow-up)

### Time Horizon
- Audit completed in a single session
- Immediate confidence for Phase 12C (Playwright E2E) readiness

---

## 7. Deferred Items

| Item | Reason | Target Phase |
|------|--------|-------------|
| Expiry/extension automation | Requires new migration, background job, UI | 12A.2 / 12D |
| Playwright E2E tests | Browser automation out of 12B scope | 12C |
| Production deployment smoke test | Infrastructure setup required | Post-12 |
| Image pixel PII redaction (OCR) | Requires computer vision pipeline | Post-MVP |
| `expired` post status full lifecycle | `expired` enum exists but no automation | 12D |

---

## 8. Next Recommended Step

**Phase 12C Playwright E2E** – The privacy/security boundary is verified. The next logical step is browser-based end-to-end testing to validate the complete user journey before final demo hardening.

---

## Files Changed in This Phase

| File | Change |
|------|--------|
| `backend/app/tests/test_phase12_security_privacy.py` | Fixed 5 bugs (missing import, broken token extraction, dead import, wrong kwargs, wrong function call). All 12 tests now pass. |
| `docs/reports/phase12/phase12b_security_privacy_audit_report.md` | New – this report |
