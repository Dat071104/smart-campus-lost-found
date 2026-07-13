# Durable Uploads (current state)

## Current behavior

User-uploaded images are stored on the Docker named volume mounted at
`/app/uploads` in the backend container:

- Compose logical volume: `uploads_data`
- In the default local project name, Docker materializes that as
  `infra_uploads_data`

A fresh named volume is often created as `root:root`. The backend image therefore
starts with `scripts/docker-entrypoint.sh`, which:

1. creates `/app/uploads` if needed,
2. `chown`s the mount to `appuser:appgroup` (uid/gid 1001) and **fails closed**
   if ownership cannot be fixed,
3. probes writability as uid 1001 before start,
4. drops privileges with `setpriv` so PID 1 is appuser (1001:1001).

The app process does **not** remain root. If the mount cannot be made writable
for appuser, uvicorn does not start. Persistence across normal
`docker compose up/down`, container recreation, and image rebuilds on the same
host comes from the named volume being external to the container filesystem.

**Operator note:** `docker compose exec` defaults to root (image has no
`USER appuser`). For ownership/write proofs use
`docker compose exec --user 1001:1001 …`. See
`docs/deploy/G_PERSIST_01_UPLOAD_RECREATION_SMOKE.md`.

## What this does protect against

- backend container replacement
- frontend container replacement
- normal `docker compose down` followed by `up`
- local image rebuilds
- host reboots, as long as Docker keeps the volume data intact

## What this does not protect against

- `docker compose down -v`
- manual `docker volume rm ...`
- host disk failure
- multi-host deployments
- object-storage needs such as shared access, lifecycle rules, or CDN delivery

This means the current upload path is **durable single-host local storage**, not
cloud object storage.

## Backup expectations

Treat the uploads volume as state that needs explicit backup before risky
maintenance or before moving the stack to another machine.

One practical PowerShell pattern is to archive the volume with a throwaway
container:

```powershell
New-Item -ItemType Directory -Force infra\backups | Out-Null
docker run --rm `
  -v infra_uploads_data:/volume:ro `
  -v "${PWD}\infra\backups:/backup" `
  alpine sh -c "tar -czf /backup/uploads_data.tgz -C /volume ."
```

If `COMPOSE_PROJECT_NAME` changes, the real Docker volume name changes too.
Check the exact name first:

```powershell
docker volume ls --format "{{.Name}}" | Select-String "uploads_data"
```

## Restore expectations

Restoring replaces the volume contents on the target host:

```powershell
docker run --rm `
  -v infra_uploads_data:/volume `
  -v "${PWD}\infra\backups:/backup" `
  alpine sh -c "rm -rf /volume/* && tar -xzf /backup/uploads_data.tgz -C /volume"
```

Run restore only when the app is stopped or when you are willing to accept that
in-flight writes can be lost.

## Migration expectations

For another single-host Docker machine:

1. stop the stack
2. back up the volume
3. transfer the archive
4. restore into the destination host's uploads volume
5. start the stack

For anything beyond a single host, the current design is not enough.

## Future direction (documented, not built)

If the school later needs real production durability or scale, the next step is
an S3-compatible object store with:

- opaque object keys instead of local file paths
- explicit bucket lifecycle and backup policy
- migration of existing volume-backed files into object storage
- app-level configuration for storage backend selection

That is future work. The current repo does **not** implement S3, MinIO, signed
URLs, or CDN delivery.
