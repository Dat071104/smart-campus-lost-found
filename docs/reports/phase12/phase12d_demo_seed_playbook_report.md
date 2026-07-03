# Phase 12D: Demo Seed / Playbook Report

## Status

`VERIFIED`

Phase 12D adds a deterministic local demo reset/seed script plus demo,
rollback, and seed inventory documentation. The seed/reset path was run in this
session and verified against the local PostgreSQL database.

Phase 13B correction: the seeded demo emails use `example.com`, not
`demo.invalid`, because runtime auth validation rejects special-use `.invalid`
addresses on login.

## Scope

Included:

- Deterministic local seed/reset command.
- Four synthetic users: lost-item user, found-item user, third/non-participant
  user, and admin.
- Five synthetic active posts: student-card-like lost/found pair, wallet,
  phone, and key.
- One match candidate, active match, active conversation, seeded messages,
  notification, open report, and audit marker.
- Demo playbook, rollback playbook, and seed inventory.

Excluded:

- No schema change.
- No public API contract change.
- No new AI behavior.
- No AI title/rewrite/soft-PII runtime promotion.
- No OCR, image redaction, vision, AI moderation, or AI matching authority.
- No expiry automation or scheduler.

## Commands Run

| Command | Result |
| --- | --- |
| `git status --short` | Clean output. |
| `git status --short --ignored=matching --untracked-files=all` | Tracked tree clean; ignored local artifacts present (`.agent_ops/`, caches, `.venv/`, uploads, `frontend/dist/`, `frontend/node_modules/`, Playwright outputs). |
| `docker compose -f infra/docker-compose.yml up -d db` | First attempt failed because Docker Desktop was unavailable; rerun after Docker was started: `Container infra-db-1 Started`. |
| `docker compose -f infra/docker-compose.yml exec db pg_isready -U postgres -d campus_lost_found` | `/var/run/postgresql:5432 - accepting connections`. |
| `cd backend; .\.venv\Scripts\python -m alembic upgrade head` | Completed successfully. |
| `cd backend; .\.venv\Scripts\python -m alembic current` | `f1e2d3c4b5a6 (head)`. |
| `cd backend; .\.venv\Scripts\python -m pytest app/tests/test_phase12_admin.py app/tests/test_phase12_security_privacy.py -q` | `17 passed`, 1 Starlette deprecation warning. |
| `cd frontend; npm run build` | Passed; Vite built `138 modules`, output JS `468.19 kB`. |
| `cd backend; .\.venv\Scripts\python scripts\demo_seed.py --reset` | Passed; seeded `users=4 posts=5 candidates=1 matches=1 conversations=1 reports=1`. |
| `cd backend; .\.venv\Scripts\python -m py_compile scripts\demo_seed.py` | Passed. |
| `cd backend; .\.venv\Scripts\python scripts\demo_seed.py --list` | Passed; listed the seeded inventory without modifying data. |
| DB probe via SQLAlchemy counts/assertions | Passed: `demo_probe=PASS {'users': 4, 'posts': 5, 'active_posts': 5, 'candidates': 1, 'matches': 1, 'conversations': 1, 'messages': 3, 'open_reports': 1}`. |
| `cd frontend; node node_modules/@playwright/test/cli.js test e2e/01-smoke.spec.ts` | Passed: `2 passed (13.0s)`. This command runs existing E2E global setup first. |
| `cd frontend; node node_modules/@playwright/test/cli.js test` | Passed: `18 passed (27.1s)`. This command runs existing E2E global setup first. |
| Final `cd backend; .\.venv\Scripts\python scripts\demo_seed.py --reset` | Passed; restored Phase 12D demo state after Playwright reset the DB to E2E state. |
| Final DB probe via SQLAlchemy counts/assertions | Passed: `final_demo_probe=PASS {'users': 4, 'posts': 5, 'active_posts': 5, 'candidates': 1, 'matches': 1, 'conversations': 1, 'messages': 3, 'open_reports': 1}`. |

## Seed Data Inventory

Accounts use password `DemoPassword123!`.

| Email | Role | Locale |
| --- | --- | --- |
| `demo-lost-user@example.com` | user | en |
| `demo-found-user@example.com` | user | vi |
| `demo-third-user@example.com` | user | en |
| `demo-admin@example.com` | admin | en |

| Seed Key | Type | Category | Status | Purpose |
| --- | --- | --- | --- | --- |
| `lost_student_card` | lost | student_card | active | Public privacy and match/chat source. |
| `found_student_card` | found | student_card | active | Match/chat counterpart. |
| `lost_wallet` | lost | wallet | active | Feed/search/detail. |
| `found_phone` | found | phone | active | Report/admin moderation. |
| `found_key` | found | key | active | Feed/search/detail. |

Seeded state:

- One active high-score match candidate, score `92.0`.
- One active match and one active conversation.
- Three synthetic conversation messages.
- One `match_started` notification.
- One open privacy report.
- One `demo_seed_created` audit log.

## Verification Evidence

The reset command produced:

```text
Phase 12D demo seed complete.
password=DemoPassword123!
Phase 12D demo seed inventory
users=4 posts=5 candidates=1 matches=1 conversations=1 reports=1
```

Playwright note: the current Playwright harness has a Phase 12C global setup
that resets the database to its own E2E seed. Therefore Playwright was used as
regression evidence, then the Phase 12D seed was rerun and probed again to
prove the final database state is the demo state.

## Limitations

- The reset command is destructive and local/demo-only.
- The seed proves a known DB state, not production deployment readiness.
- Mode 1 has no dedicated frontend Mode 1 indicator/control UI. The current
  safe explanation remains category suggestion only via
  `docs/demo/AI_MODE_DEMO_SCRIPT.md`.
- OCR, image redaction, AI rewrite/title/soft-PII, AI moderation, and AI
  matching authority remain excluded.

## Benefits

- Future demos can start from one known command.
- Reset is repeatable and rollbackable after destructive demo actions.
- Synthetic data covers the main browser story: feed, privacy, matching, chat,
  report, admin moderation, and VI/EN smoke.
- Stable IDs reduce drift between runs.

## Costs

- The seed script uses direct DB writes, so it must track model changes.
- Reset destroys local app data.
- The demo package adds another maintenance surface alongside E2E seed helpers.

## Risks

- Running `--reset` against the wrong database would destroy data; docs warn
  that it is local/demo-only.
- If UI routes change, the playbook steps may need updates even if seed data
  remains valid.
- Admin restore/dismiss demo sequencing requires reset or a second open report
  because hide transitions the seeded open report to actioned/reviewed state.

## Time Horizon

Short term: use for final local demos and Phase 13 production-like smoke.

Medium term: revisit after Docker readiness so the seed can be included in a
fresh compose run.

Long term: replace or supplement direct DB writes with a supported admin/demo
API only if such an API is intentionally added later.
