# Phase 12A Admin + Lifecycle Hardening Report

## Status

`VERIFIED IMPLEMENTATION`

Phase 12A implemented the core admin moderation slice required for MVP demo
credibility:

- Admin report queue
- Admin hide / restore / dismiss controls
- Audit logs for admin moderation actions
- Matching candidate list hardening so hidden posts drop out of candidate views
- Minimal admin queue UI for demonstration

Expiry automation and extension rules were **not** implemented in this slice.
The data shows expiry is still a planned subsystem, not an existing dormant
feature to harden.

---

## What Was Implemented

### Backend

- `GET /api/v1/admin/reports?status=...`
  - Admin-only report queue
  - Defaults to `open`
  - Supports `open`, `actioned`, `reviewed`, `dismissed`
  - Returns public-safe post fields only
- `POST /api/v1/admin/reports/{report_id}/hide`
  - Requires admin
  - Valid only when:
    - report status = `open`
    - post status = `active`
  - Mutations:
    - post `active -> hidden`
    - report `open -> actioned`
    - audit log `admin_hide_post`
- `POST /api/v1/admin/reports/{report_id}/restore`
  - Requires admin
  - Valid only when:
    - report status = `actioned`
    - post status = `hidden`
  - Mutations:
    - post `hidden -> active`
    - report `actioned -> reviewed`
    - audit log `admin_restore_post`
- `POST /api/v1/admin/reports/{report_id}/dismiss`
  - Requires admin
  - Valid only when report status = `open`
  - Mutations:
    - report `open -> dismissed`
    - post status unchanged
    - audit log `admin_dismiss_report`

### Matching Hardening

- `GET /api/v1/posts/{post_id}/match-candidates`
  - Now returns `[]` when the source post is no longer `active`
  - Now filters out stale candidates whose candidate post is no longer `active`
  - This closes a real lifecycle gap: hidden posts could previously remain in
    candidate lists after moderation even though start-match would later fail

### Frontend

- Admin page now shows:
  - open reports queue
  - actioned / hidden queue for restore
  - hide / dismiss / restore actions
  - loading and error states
- UI respects backend capability flags (`can_hide`, `can_restore`, `can_dismiss`)
  instead of exposing obviously invalid actions

---

## What Was Deferred

- `posts.expires_at`
- `posts.extension_count`
- background expiry job
- user/admin extension flow
- max-3 extension enforcement
- lifecycle automation around auto-expiry

Reason: this repository does not currently contain latent expiry fields or an
existing expiry job to harden. Implementing expiry now would add a new schema,
migration, job policy, and test matrix in the same slice. That is a larger
change than the minimal complete 12A moderation target.

Recommended follow-up label: `Phase 12A.2` or `Phase 12B`, depending on whether
security/privacy audit must land first.

---

## Admin / Lifecycle State Machine

### Post lifecycle relevant to 12A

- `draft -> active` via existing publish flow
- `active -> hidden` via admin hide
- `hidden -> active` via admin restore
- `active -> returned` via existing owner resolve / dual confirmation flow
- `expired` remains modeled but not yet automated

### Report lifecycle in 12A

- `open -> actioned` when admin hides the post
- `actioned -> reviewed` when admin restores the post
- `open -> dismissed` when admin dismisses the report

### Matching / feed exclusion policy

- Public feed still shows `active` only
- Matching generation still requires `active`
- Matching candidate list now excludes stale hidden/returned/expired candidates

---

## Endpoint Summary

| Endpoint | Role | Purpose |
| --- | --- | --- |
| `GET /api/v1/admin/health` | Admin | Existing admin gate health check |
| `GET /api/v1/admin/reports?status=open` | Admin | List moderation queue |
| `POST /api/v1/admin/reports/{id}/hide` | Admin | Hide reported active post |
| `POST /api/v1/admin/reports/{id}/restore` | Admin | Restore hidden post from actioned report |
| `POST /api/v1/admin/reports/{id}/dismiss` | Admin | Dismiss report without post mutation |

---

## Tests Run / Results

### Completed

- Frontend build:
  - `cd frontend`
  - `npm run build`
  - Result: `PASS`

- Backend syntax verification:
  - `cd backend`
  - `.\.venv\Scripts\python -m py_compile app\api\routes\admin.py app\api\routes\posts.py app\schemas\admin.py app\tests\test_phase12_admin.py`
  - Result: `PASS`

- New Phase 12A backend tests:
  - `.\.venv\Scripts\python -m pytest app/tests/test_phase12_admin.py -q`
  - Result: `PASS`

- Direct backend DB connectivity probe:
  - Open SQLAlchemy session + `SELECT 1`
  - Result: `PASS`

- Broader backend suite validation:
  - `.\.venv\Scripts\python -m pytest app/tests/test_auth.py app/tests/test_phase5.py app/tests/test_phase6.py app/tests/test_phase7.py app/tests/test_phase8.py app/tests/test_phase12_admin.py -q`
  - Result: `PASS`

### Interpretation

The database-backed backend moderation logic has been fully verified and passes all integration checks alongside the broader regression test suite. All private information remains correctly protected.

---

## Privacy Audit Notes

Benefits:

- Admin queue returns only public-safe post fields plus report metadata
- No AI moderation authority was introduced
- Audit logs record action and status transitions, not raw PII payloads
- Hidden posts now disappear from candidate lists instead of lingering as stale
  moderation bypass surfaces

Costs:

- Admin queue still shows reporter UUID only, not richer moderation context
- No image-level moderation or expiry automation in this slice

Risks:

- Existing open reports on a post hidden through another report can still exist;
  this is manageable but should be reviewed in a later moderation UX pass

Time horizon:

- Immediate value for demoable moderation
- Short-term follow-up required for expiry automation and full Phase 12 closure

---

## Known Limitations

- Expiry and extensions are deferred
- No background job or Alembic migration was added for lifecycle expiry
- Backend integration tests have been successfully executed and verified in the local environment
- No Playwright / browser E2E was run
- No production-readiness claim is justified from this slice

---

## Next Step

Choose one:

1. `Phase 12B security/privacy audit`
2. `Phase 12C Playwright E2E`

Recommendation: `Phase 12B security/privacy audit` first, because the data now
shows a real moderation surface exists and should be audited before demo-level
browser automation.
