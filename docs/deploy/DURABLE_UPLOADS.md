# Durable Uploads (current state)

## Current behavior

User-uploaded images are stored on the Docker named volume mounted at
`/app/uploads` in the backend container:

- Compose logical volume: `uploads_data`
- In the default local project name, Docker materializes that as
  `infra_uploads_data`

The data shows this is **durable across normal `docker compose up/down`,
container recreation, and image rebuilds on the same host** because the volume
is external to the container filesystem.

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
