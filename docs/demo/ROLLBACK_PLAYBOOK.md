# Phase 12D Rollback / Reset Playbook

## Restore Clean Demo State

Run:

```powershell
cd backend
.\.venv\Scripts\python scripts\demo_seed.py --reset
```

Expected result:

- The local app data tables are truncated.
- Four synthetic users are recreated.
- Five active synthetic posts are recreated.
- One match candidate, one active match, one active conversation, one open
  report, one notification, and one audit record are recreated.

## Inspect Current Demo State

Run:

```powershell
cd backend
.\.venv\Scripts\python scripts\demo_seed.py --list
```

Expected seeded counts:

`users=4 posts=5 candidates=1 matches=1 conversations=1 reports=1`

## Data Destroyed by Reset

`--reset` destroys all local records in:

`audit_logs`, `reports`, `match_confirmations`, `matches`, `conversations`,
`messages`, `notifications`, `match_candidates`, `posts`, `background_jobs`,
`post_images`, and `users`.

Do not run this against a shared, staging, or production database. This command
is for local demo reset only.

## If a Demo Flow Changes Data

Use `--reset` again. The script uses stable synthetic records and recreates the
same known demo state each time.

## If Reset Fails

1. Start the database:
   ```powershell
   docker compose -f infra/docker-compose.yml up -d db
   ```
2. Verify readiness:
   ```powershell
   docker compose -f infra/docker-compose.yml exec db pg_isready -U postgres -d campus_lost_found
   ```
3. Apply migrations:
   ```powershell
   cd backend
   .\.venv\Scripts\python -m alembic upgrade head
   ```
4. Run the reset command again.
