# Phase 12D Demo Playbook

This playbook is authoritative for Phase 12D. `docs/demo/DEMO_SCRIPT.md` is an
older scenario outline; use this file for the repeatable seeded demo.

## Setup

1. Start the database:
   ```powershell
   docker compose -f infra/docker-compose.yml up -d db
   ```
2. Apply migrations:
   ```powershell
   cd backend
   .\.venv\Scripts\python -m alembic upgrade head
   ```
3. Reset to the known demo state:
   ```powershell
   cd backend
   .\.venv\Scripts\python scripts\demo_seed.py --reset
   ```
4. Run backend and frontend with the existing local commands or Playwright
   webServer configuration.

All seeded credentials use password `DemoPassword123!`.

## Mode 0 Deterministic Full Flow

Use `USE_LOCAL_AI=false` or the default disabled AI config.

1. Log in as `demo-lost-user@example.com`.
2. Open the feed and find `FAKE DEMO - [Lost] Student card`.
3. Confirm public text is generic and marked `FAKE DEMO`.
4. Create a new lost/found draft manually if desired, preview it, then publish.
5. Confirm the public feed/detail view shows sanitized public fields only.

Expected result: the app works without AI. Preview/publish remain deterministic
and do not call AI title, rewrite, soft-PII, OCR, or moderation paths.

**E2E note:** the full deterministic Playwright suite is only a green bar under
Mode 0 (AI capabilities off). See
`docs/runbooks/playwright-deterministic-mode0.md`. Do not report discovery
counts or AI-enabled compose reuse as a full-suite pass.

## Public Privacy Preview / Publish

1. Log in as any seeded user.
2. Create a draft with obviously fake private details.
3. Preview before publish.
4. Confirm the public title/description are sanitized and private fields are
   not visible in the public preview.
5. Publish and open the public detail page.

Expected result: public pages expose only public-safe fields. Raw private fields
remain private.

## Feed / Search / Detail

1. Open the feed.
2. Search/filter for:
   - `student card`
   - `wallet`
   - `phone`
   - `key`
3. Open a detail page for each category.

Expected result: the seeded active public posts are visible and clearly marked
`FAKE DEMO`.

## Matching / Chat

1. Log in as `demo-lost-user@example.com`.
2. Open "My Posts".
3. Use the lost student-card-like post and inspect match candidates.
4. Open the existing chat/conversation path.
5. Send a short synthetic message if needed.
6. Optionally log in as `demo-found-user@example.com` to view the other side.

Expected result: the seeded student-card-like lost/found pair has one active
match candidate, one active match, and one active conversation. Non-participants
must not be able to read the conversation.

### H1 — post-publish candidate scan (truthful wording)

After publishing an active lost/found post, the system may run **one** best-effort
candidate scan for that post. Candidates can appear under My Posts without
pressing “Run candidate check” first. Manual re-run remains available.

**Say:** automatic post-publish scan for candidates.
**Do not say:** continuous watching, background worker, or automatic alerts /
match/chat start from the scan alone.

### H2/H3 — browser-local draft resume (truthful wording)

Optional local resume stores only post type, category, and event times for the
same user on this browser/device. Free-text description/location and private
proof are never stored or restored. Any in-app reminder is local, not push.

## Admin Report Hide / Restore / Dismiss

1. Log in as `demo-admin@example.com`.
2. Open the admin report queue.
3. Confirm one open privacy report exists for the seeded found phone post.
4. Hide the reported post.
5. Confirm the post is no longer visible in the public feed/detail.
6. Restore the post from the reviewed/actioned state if the UI path is
   available.
7. Run reset before demonstrating dismiss, or create/report another synthetic
   post, then dismiss that open report.

Expected result: admin moderation is human/admin-driven. No AI moderation is
used or claimed.

## VI / EN Smoke

1. Log in as `demo-found-user@example.com` to cover a VI-locale seeded user.
2. Log in as `demo-lost-user@example.com` or `demo-admin@example.com` to
   cover EN-locale seeded users.
3. Navigate feed, detail, chat, and admin/report surfaces where available.

Expected result: both locale paths remain navigable. This is a smoke check, not
a full translation audit.

## Mode 1 Explanation

Mode 1 remains category suggestion only. There is no dedicated frontend Mode 1
indicator or AI-control UI in the current frontend, so do not present Mode 1 as
a separate visible browser workflow.

Use `docs/demo/AI_MODE_DEMO_SCRIPT.md` for the backend-supported category
suggestion explanation. Do not claim runtime AI title generation, rewrite,
soft-PII detection, OCR/image redaction, AI moderation, or AI matching
authority.

## Reset Between Runs

Run:

```powershell
cd backend
.\.venv\Scripts\python scripts\demo_seed.py --reset
```

This destroys local app data and recreates the known synthetic demo state.
