# Postgres Backup and Restore Runbook

This runbook covers the local `pg_dump` backup flow added for TODO-P5. It is
documented for Compose-based grading and local recovery; it is not a full cloud
ops plan.

## Prerequisites

- PostgreSQL client tools are available on the runner `PATH` (`pg_dump`,
  `pg_restore`).
- Root `.env` contains the DB vars used by Compose plus the backup path:
  `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_DB`, `POSTGRES_USER`,
  `POSTGRES_PASSWORD`, `DB_BACKUP_DIR`.

## Create a backup

From the repo root:

```powershell
py -3 .\infra\scripts\pg_backup.py
```

The script auto-loads root `.env` when those variables are not already present
in the process environment and writes a timestamped custom-format dump under
`DB_BACKUP_DIR` (gitignored by design).

## Restore a backup

Pick the dump file you want to restore, then run:

```powershell
$env:PGPASSWORD = $env:POSTGRES_PASSWORD
pg_restore --clean --if-exists --no-owner --no-privileges --host $env:POSTGRES_HOST --port $env:POSTGRES_PORT --username $env:POSTGRES_USER --dbname $env:POSTGRES_DB .\infra\backups\campus_lost_found-YYYYMMDDTHHMMSSZ.dump
Remove-Item Env:PGPASSWORD
```

## Notes

- The password is passed via `PGPASSWORD`, not CLI args, so it does not appear
  in process argv.
- `POSTGRES_HOST=localhost` is the correct host for the default host-side
  Compose workflow because the backend container's internal `db` hostname does
  not resolve from the Windows host shell.
