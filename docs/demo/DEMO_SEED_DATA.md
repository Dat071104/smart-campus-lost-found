# Phase 12D Demo Seed Data

Authoritative seed command:

```powershell
cd backend
.\.venv\Scripts\python scripts\demo_seed.py --reset
```

Read-only inventory command:

```powershell
cd backend
.\.venv\Scripts\python scripts\demo_seed.py --list
```

## Reset Behavior

`--reset` is destructive for local/demo app data. It truncates these tables:

`audit_logs`, `reports`, `match_confirmations`, `matches`, `conversations`,
`messages`, `notifications`, `match_candidates`, `posts`, `background_jobs`,
`post_images`, and `users`.

Use it only against a local demo database. It is not a production migration and
does not change schema.

## Accounts

All accounts are synthetic. Password for every seeded account:

`DemoPassword123!`

| Role | Email | Locale | Purpose |
| --- | --- | --- | --- |
| Lost-item user | `demo-lost-user@demo.invalid` | EN | Owns the seeded lost student-card-like post and starts the seeded match/chat path. |
| Found-item user | `demo-found-user@demo.invalid` | VI | Owns found items and receives the seeded chat/notification path. |
| Third user | `demo-third-user@demo.invalid` | EN | Owns unrelated posts and reports a seeded post. |
| Admin | `demo-admin@demo.invalid` | EN | Uses the admin report queue for hide/restore/dismiss flows. |

## Posts

All titles and descriptions start with `FAKE DEMO`. Private fields are also
synthetic and exist only so the privacy preview/public API boundary can be
demonstrated.

| Stable Seed Key | Type | Category | Owner | Status | Demo Use |
| --- | --- | --- | --- | --- | --- |
| `lost_student_card` | lost | student_card | `demo-lost-user@demo.invalid` | active | Public privacy preview, match source, chat path. |
| `found_student_card` | found | student_card | `demo-found-user@demo.invalid` | active | Match-ready pair for `lost_student_card`. |
| `lost_wallet` | lost | wallet | `demo-third-user@demo.invalid` | active | Feed/search/filter demo. |
| `found_phone` | found | phone | `demo-found-user@demo.invalid` | active | Reportable post for admin moderation. |
| `found_key` | found | key | `demo-third-user@demo.invalid` | active | Feed/search/filter demo. |

## Match, Chat, Report State

| State | Inventory |
| --- | --- |
| Match candidate | One high-score active candidate from `lost_student_card` to `found_student_card`, score `92.0`. |
| Match | One active match for the student-card-like pair. |
| Conversation | One active conversation with one system message and two synthetic participant messages. |
| Notification | One seeded `match_started` notification for the found-item user. |
| Report | One open privacy report against `found_phone`, submitted by the third user. |
| Audit log | One `demo_seed_created` audit record. |

## Included / Excluded

Included:

- Deterministic local seed/reset command.
- Synthetic demo users, public active posts, match-ready pair, chat path,
  report/admin moderation path, and VI/EN account coverage.
- Stable UUIDs generated from a fixed namespace so repeated resets produce the
  same record IDs.

Excluded:

- No database schema change.
- No public API contract change.
- No new AI behavior.
- No OCR, image redaction, AI title/rewrite, AI moderation, or AI soft-PII
  runtime path.
