# G-PERSIST-01 — Uploads volume recreation smoke

**Purpose:** Prove a fresh mounted uploads volume is writable by the runtime app
user (uid/gid 1001), survives backend container recreation, and serves uploaded
objects through the application path.

**Safety:** Never run `docker compose down -v` against the normal `infra`
project. This smoke uses an **isolated** Compose project name and ports so the
operator's production-like `infra_uploads_data` / `infra_db_data` are untouched.

## Architecture under test

- Image entrypoint runs briefly as root, `chown`s `/app/uploads`, verifies
  writability as uid 1001, then `exec setpriv` so **PID 1 is appuser (1001:1001)**.
- Because Dockerfile does **not** set `USER appuser`, `docker compose exec`
  without `--user` defaults to **root**. Ownership/write proofs must therefore
  use `docker compose exec --user 1001:1001` (or `-u 1001:1001`).
- Keep root only where genuinely needed (e.g. optional root-shell debug). Alembic
  migrations only need DB network access; this runbook uses default root for
  migrate convenience, then forces 1001 for FS probes.
- Public upload JSON returns `id` / `url` (not a raw filesystem path). After a
  successful 201, the **storage key** is the new filename under `/app/uploads`
  (hex + extension), captured via `exec --user 1001:1001` for presence checks.

## Prerequisites

- Docker Desktop running
- Ports `18080` (backend) and `15432` (Postgres) free on the host
- Windows PowerShell 5.1+ (uses `curl.exe`, not the `curl` alias)
- Repo root as working directory

## Isolated smoke (recommended)

Copy the entire block into PowerShell from the repository root. The script is
fail-closed: it throws before printing `G-PERSIST-01 PASS` if any gate fails.
Token-bearing responses live only under a unique temp directory removed in
`finally` (success or failure).

```powershell
# G-PERSIST-01 isolated smoke — Windows PowerShell 5.1 compatible
# From repository root only. Never uses infra_* volume teardown.

$ErrorActionPreference = 'Stop'
$proj = 'stageg_persist'
$base = 'http://127.0.0.1:18080/api/v1'
$smokeDir = Join-Path $env:TEMP ("gpersist01-" + [guid]::NewGuid().ToString('N'))
$passPrinted = $false
$gates = [ordered]@{}

function Write-Gate([string]$Name, [string]$Detail) {
  $gates[$Name] = $Detail
  Write-Host ("[gate] {0}: {1}" -f $Name, $Detail)
}

function Invoke-CurlExpect {
  param(
    [Parameter(Mandatory = $true)][string]$Name,
    [Parameter(Mandatory = $true)][int]$ExpectedStatus,
    [Parameter(Mandatory = $true)][string]$OutFile,
    [Parameter(Mandatory = $true)][string[]]$CurlArgs
  )
  $metaFile = "$OutFile.httpstatus"
  if (Test-Path -LiteralPath $metaFile) { Remove-Item -LiteralPath $metaFile -Force }
  $allArgs = @('-sS', '-o', $OutFile, '-w', '%{http_code}') + $CurlArgs
  $httpRaw = & curl.exe @allArgs 2>&1
  $exitCode = $LASTEXITCODE
  if ($exitCode -ne 0) {
    $bodyPeek = ''
    if (Test-Path -LiteralPath $OutFile) {
      $bodyPeek = (Get-Content -LiteralPath $OutFile -Raw -ErrorAction SilentlyContinue)
      if ($bodyPeek -and $bodyPeek.Length -gt 400) { $bodyPeek = $bodyPeek.Substring(0, 400) }
    }
    throw ("{0}: curl.exe exit={1} output={2} body={3}" -f $Name, $exitCode, $httpRaw, $bodyPeek)
  }
  $statusText = ("{0}" -f $httpRaw).Trim()
  if ($statusText -notmatch '^\d{3}$') {
    throw ("{0}: expected HTTP status digits, got: {1}" -f $Name, $statusText)
  }
  $status = [int]$statusText
  [System.IO.File]::WriteAllText($metaFile, $statusText)
  if ($status -ne $ExpectedStatus) {
    $bodyPeek = ''
    if (Test-Path -LiteralPath $OutFile) {
      $bodyPeek = (Get-Content -LiteralPath $OutFile -Raw -ErrorAction SilentlyContinue)
      if ($bodyPeek -and $bodyPeek.Length -gt 400) { $bodyPeek = $bodyPeek.Substring(0, 400) }
    }
    throw ("{0}: expected HTTP {1}, got {2}. body={3}" -f $Name, $ExpectedStatus, $status, $bodyPeek)
  }
  Write-Host ("[http] {0}: HTTP {1} (curl exit 0)" -f $Name, $status)
  return $status
}

function Assert-Pid1Appuser {
  param([string]$Label)
  $raw = docker compose -p $proj -f infra/docker-compose.yml exec -T backend `
    sh -c "grep -E '^(Name|Uid|Gid)' /proc/1/status; tr '\0' ' ' < /proc/1/cmdline; echo"
  if ($LASTEXITCODE -ne 0) { throw ("{0}: docker exec failed exit={1}" -f $Label, $LASTEXITCODE) }
  $text = ($raw | Out-String)
  if ($text -notmatch 'Name:\s*uvicorn') { throw ("{0}: PID1 is not uvicorn`n{1}" -f $Label, $text) }
  if ($text -notmatch 'Uid:\s*1001\s+1001\s+1001\s+1001') {
    throw ("{0}: PID1 Uid is not 1001`n{1}" -f $Label, $text)
  }
  if ($text -notmatch 'Gid:\s*1001\s+1001\s+1001\s+1001') {
    throw ("{0}: PID1 Gid is not 1001`n{1}" -f $Label, $text)
  }
  Write-Gate $Label 'PID1 uvicorn uid/gid 1001'
}

function Assert-WriteAs1001 {
  param([string]$Label, [string]$MarkerName)
  $cmd = "id; test -w /app/uploads || exit 12; touch /app/uploads/$MarkerName || exit 13; ls -la /app/uploads/$MarkerName; echo WRITE_OK_AS_1001"
  $raw = docker compose -p $proj -f infra/docker-compose.yml exec -T --user 1001:1001 backend sh -c $cmd
  if ($LASTEXITCODE -ne 0) { throw ("{0}: uid 1001 write failed exit={1}`n{2}" -f $Label, $LASTEXITCODE, ($raw | Out-String)) }
  $text = ($raw | Out-String)
  if ($text -notmatch 'uid=1001') { throw ("{0}: exec user is not 1001`n{1}" -f $Label, $text) }
  if ($text -notmatch 'WRITE_OK_AS_1001') { throw ("{0}: missing WRITE_OK_AS_1001`n{1}" -f $Label, $text) }
  Write-Gate $Label 'writable as uid 1001'
}

function Get-NewestStorageKeyAs1001 {
  # Public upload JSON intentionally omits storage_key; volume filename IS the key.
  $raw = docker compose -p $proj -f infra/docker-compose.yml exec -T --user 1001:1001 backend `
    sh -c "ls -1t /app/uploads 2>/dev/null | grep -E '^[0-9a-f]{32}\.(png|jpe?g|webp)$' | head -n 1"
  if ($LASTEXITCODE -ne 0) { throw ("list storage keys failed exit={0}" -f $LASTEXITCODE) }
  $key = (("{0}" -f $raw).Trim() -split "`n" | Where-Object { $_.Trim() -ne '' } | Select-Object -First 1)
  if (-not $key) { throw 'no storage_key file found under /app/uploads as uid 1001' }
  return $key.Trim()
}

function Assert-StorageKeyPresentAs1001 {
  param([string]$Label, [string]$StorageKey)
  $raw = docker compose -p $proj -f infra/docker-compose.yml exec -T --user 1001:1001 backend `
    sh -c "test -f /app/uploads/$StorageKey && echo FILE_PRESENT"
  if ($LASTEXITCODE -ne 0) { throw ("{0}: storage_key missing: {1}" -f $Label, $StorageKey) }
  if (("{0}" -f $raw) -notmatch 'FILE_PRESENT') {
    throw ("{0}: storage_key not present: {1}" -f $Label, $StorageKey)
  }
  Write-Gate $Label ("storage_key present: {0}" -f $StorageKey)
}

try {
  New-Item -ItemType Directory -Path $smokeDir -Force | Out-Null
  Write-Host ("temp_dir={0}" -f $smokeDir)

  $env:COMPOSE_PROJECT_NAME = $proj
  $env:BACKEND_PORT = '18080'
  $env:POSTGRES_PORT = '15432'
  $env:DATABASE_URL = 'postgresql+psycopg://postgres:postgres@db:5432/campus_lost_found'
  $env:JWT_SECRET_KEY = 'stageg-persist-smoke-jwt-secret-32chars-min'

  # 1) Build + start only db + backend under isolated project name
  docker compose -p $proj -f infra/docker-compose.yml up -d --build db backend
  if ($LASTEXITCODE -ne 0) { throw "compose up --build failed exit=$LASTEXITCODE" }

  # 2) Wait for health
  $healthy = $false
  for ($i = 0; $i -lt 40; $i++) {
    try {
      $healthOut = Join-Path $smokeDir 'health.json'
      $st = Invoke-CurlExpect -Name 'health' -ExpectedStatus 200 -OutFile $healthOut -CurlArgs @("$base/health")
      if ($st -eq 200) { $healthy = $true; break }
    } catch {
      Start-Sleep -Seconds 3
    }
  }
  if (-not $healthy) { throw 'backend did not become healthy on :18080' }
  Write-Gate 'health' 'HTTP 200'

  # migrate empty isolated DB (root default exec OK — DB only)
  docker compose -p $proj -f infra/docker-compose.yml exec -T backend sh -c 'alembic upgrade head'
  if ($LASTEXITCODE -ne 0) { throw "alembic upgrade head failed exit=$LASTEXITCODE" }
  Write-Gate 'migrate' 'alembic upgrade head ok'

  # 3a) PID 1 = 1001
  Assert-Pid1Appuser -Label 'pid1_before'

  # 3b) Fresh volume write as 1001
  Assert-WriteAs1001 -Label 'write_before' -MarkerName '.gpersist_probe_before'

  # 4) App path: register → draft → upload → retrieve
  $email = "gpersist$([guid]::NewGuid().ToString('N').Substring(0,10))@example.edu"
  $regBody = Join-Path $smokeDir 'reg-body.json'
  $regOut = Join-Path $smokeDir 'reg-out.json'
  $draftBody = Join-Path $smokeDir 'draft-body.json'
  $draftOut = Join-Path $smokeDir 'draft-out.json'
  $uploadOut = Join-Path $smokeDir 'upload1-out.json'
  $getOut = Join-Path $smokeDir 'get1.bin'
  $pngPath = Join-Path $smokeDir 'smoke.png'

  [System.IO.File]::WriteAllText($regBody, "{`"email`":`"$email`",`"password`":`"DemoPassword123!`",`"locale`":`"vi`"}")
  Invoke-CurlExpect -Name 'register' -ExpectedStatus 201 -OutFile $regOut -CurlArgs @(
    '-X', 'POST', "$base/auth/register",
    '-H', 'Content-Type: application/json',
    '--data-binary', "@$regBody"
  ) | Out-Null
  $reg = Get-Content -LiteralPath $regOut -Raw | ConvertFrom-Json
  if (-not $reg.access_token) { throw 'register: access_token missing' }
  $token = [string]$reg.access_token
  Write-Gate 'register' ('HTTP 201 token_len={0}' -f $token.Length)

  [System.IO.File]::WriteAllText($draftBody, '{"post_type":"lost","category":"wallet","description":"G-PERSIST synthetic smoke object","location_text":"Smoke Lab"}')
  Invoke-CurlExpect -Name 'draft' -ExpectedStatus 201 -OutFile $draftOut -CurlArgs @(
    '-X', 'POST', "$base/posts/drafts",
    '-H', ("Authorization: Bearer {0}" -f $token),
    '-H', 'Content-Type: application/json',
    '--data-binary', "@$draftBody"
  ) | Out-Null
  $draft = Get-Content -LiteralPath $draftOut -Raw | ConvertFrom-Json
  if (-not $draft.id) { throw 'draft: id missing' }
  $draftId = [string]$draft.id
  Write-Gate 'draft' ("HTTP 201 id={0}" -f $draftId)

  $pngBytes = [Convert]::FromBase64String('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==')
  [System.IO.File]::WriteAllBytes($pngPath, $pngBytes)

  Invoke-CurlExpect -Name 'upload1' -ExpectedStatus 201 -OutFile $uploadOut -CurlArgs @(
    '-X', 'POST', ("{0}/posts/{1}/images?scope=public" -f $base, $draftId),
    '-H', ("Authorization: Bearer {0}" -f $token),
    '-F', ("file=@{0};type=image/png" -f $pngPath)
  ) | Out-Null
  $upload1 = Get-Content -LiteralPath $uploadOut -Raw | ConvertFrom-Json
  if (-not $upload1.id) { throw 'upload1: image id missing' }
  $imageId = [string]$upload1.id
  $storageKey = Get-NewestStorageKeyAs1001
  if (-not $storageKey) { throw 'upload1: storage_key capture failed' }
  Write-Gate 'upload1' ("HTTP 201 image_id={0} storage_key={1}" -f $imageId, $storageKey)
  Assert-StorageKeyPresentAs1001 -Label 'upload1_file' -StorageKey $storageKey

  Invoke-CurlExpect -Name 'retrieve1' -ExpectedStatus 200 -OutFile $getOut -CurlArgs @(
    '-H', ("Authorization: Bearer {0}" -f $token),
    ("{0}/images/{1}" -f $base, $imageId)
  ) | Out-Null
  $len1 = (Get-Item -LiteralPath $getOut).Length
  if ($len1 -lt 1) { throw 'retrieve1: empty body' }
  Write-Gate 'retrieve1' ("HTTP 200 bytes={0}" -f $len1)

  # 5) Force-recreate backend WITHOUT removing the volume
  docker compose -p $proj -f infra/docker-compose.yml up -d --force-recreate --no-deps backend
  if ($LASTEXITCODE -ne 0) { throw "force-recreate backend failed exit=$LASTEXITCODE" }

  $healthy2 = $false
  for ($i = 0; $i -lt 30; $i++) {
    try {
      $healthOut2 = Join-Path $smokeDir 'health-after.json'
      Invoke-CurlExpect -Name 'health_after_recreate' -ExpectedStatus 200 -OutFile $healthOut2 -CurlArgs @("$base/health") | Out-Null
      $healthy2 = $true
      break
    } catch {
      Start-Sleep -Seconds 2
    }
  }
  if (-not $healthy2) { throw 'backend unhealthy after force-recreate' }
  Write-Gate 'health_after_recreate' 'HTTP 200'

  # 5a) PID 1 still 1001
  Assert-Pid1Appuser -Label 'pid1_after'

  # 5b) appuser write + prior object present
  Assert-WriteAs1001 -Label 'write_after' -MarkerName '.gpersist_probe_after'
  Assert-StorageKeyPresentAs1001 -Label 'file_after_recreate' -StorageKey $storageKey

  # 6) Retrieve again + second upload
  $getOut2 = Join-Path $smokeDir 'get2.bin'
  Invoke-CurlExpect -Name 'retrieve2' -ExpectedStatus 200 -OutFile $getOut2 -CurlArgs @(
    '-H', ("Authorization: Bearer {0}" -f $token),
    ("{0}/images/{1}" -f $base, $imageId)
  ) | Out-Null
  $len2 = (Get-Item -LiteralPath $getOut2).Length
  if ($len2 -lt 1) { throw 'retrieve2: empty body' }
  Write-Gate 'retrieve2' ("HTTP 200 bytes={0}" -f $len2)

  $uploadOut2 = Join-Path $smokeDir 'upload2-out.json'
  Invoke-CurlExpect -Name 'upload2' -ExpectedStatus 201 -OutFile $uploadOut2 -CurlArgs @(
    '-X', 'POST', ("{0}/posts/{1}/images?scope=public" -f $base, $draftId),
    '-H', ("Authorization: Bearer {0}" -f $token),
    '-F', ("file=@{0};type=image/png" -f $pngPath)
  ) | Out-Null
  $upload2 = Get-Content -LiteralPath $uploadOut2 -Raw | ConvertFrom-Json
  if (-not $upload2.id) { throw 'upload2: image id missing' }
  $storageKey2 = Get-NewestStorageKeyAs1001
  if (-not $storageKey2) { throw 'upload2: storage_key capture failed' }
  Write-Gate 'upload2' ("HTTP 201 image_id={0} storage_key={1}" -f $upload2.id, $storageKey2)

  # Final gate inventory — only print PASS if all required keys present
  $required = @(
    'health', 'migrate', 'pid1_before', 'write_before',
    'register', 'draft', 'upload1', 'upload1_file', 'retrieve1',
    'health_after_recreate', 'pid1_after', 'write_after', 'file_after_recreate',
    'retrieve2', 'upload2'
  )
  foreach ($k in $required) {
    if (-not $gates.Contains($k)) { throw ("missing required gate: {0}" -f $k) }
  }

  Write-Host ''
  Write-Host 'G-PERSIST-01 PASS: PID1=1001; uid-1001 write; upload/retrieve; force-recreate; retrieve; second upload'
  $passPrinted = $true
}
catch {
  Write-Host ''
  Write-Host ('G-PERSIST-01 FAIL: {0}' -f $_.Exception.Message) -ForegroundColor Red
  throw
}
finally {
  # Isolated project only — never infra_*. Docker may write progress to stderr;
  # do not treat that as a terminating error under $ErrorActionPreference=Stop.
  $prevEap = $ErrorActionPreference
  $ErrorActionPreference = 'Continue'
  try {
    docker compose -p $proj -f infra/docker-compose.yml down -v --remove-orphans
    $downExit = $LASTEXITCODE
    if ($downExit -eq 0) {
      Write-Host 'cleanup: isolated compose project stageg_persist removed (down -v on project only)'
    } else {
      Write-Host ("cleanup: compose down exit={0} (verify no stageg_persist volumes remain)" -f $downExit)
    }
  } catch {
    Write-Host ('cleanup: compose down exception: {0}' -f $_.Exception.Message)
  } finally {
    $ErrorActionPreference = $prevEap
  }
  Remove-Item Env:COMPOSE_PROJECT_NAME, Env:BACKEND_PORT, Env:POSTGRES_PORT, Env:DATABASE_URL, Env:JWT_SECRET_KEY -ErrorAction SilentlyContinue
  if (Test-Path -LiteralPath $smokeDir) {
    Remove-Item -LiteralPath $smokeDir -Recurse -Force -ErrorAction SilentlyContinue
    Write-Host ("cleanup: temp_dir removed={0} exists_after={1}" -f $smokeDir, (Test-Path -LiteralPath $smokeDir))
  }
  if (-not $passPrinted) {
    Write-Host 'G-PERSIST-01 PASS was NOT printed (one or more gates failed or aborted).'
  }
}
```

## Pass criteria

| Check | Expected |
| --- | --- |
| PID 1 after start / recreate | `Uid`/`Gid` 1001 (uvicorn via setpriv) |
| Fresh volume write as 1001 | `exec --user 1001:1001` can `touch` under `/app/uploads` |
| Register / draft | HTTP **201** + `access_token` / draft `id` |
| App upload ×2 | HTTP **201** + image `id` + captured volume `storage_key` |
| Force-recreate backend (no `-v`) | Volume still writable as 1001; first storage_key still present |
| Retrieve ×2 | HTTP **200** before and after recreate |
| Isolation | No change to `infra_uploads_data` / `infra_db_data` |
| Temp cleanup | Unique `$env:TEMP\gpersist01-<guid>\` removed in `finally` |

## Fail-closed entrypoint note

If `chown` or the uid-1001 writability probe fails, the entrypoint exits non-zero
and uvicorn must not start. Operators should not replace that with `|| true`.

## Limitations

- Proves single-host Docker named-volume durability + ownership fix, not S3/object storage.
- Does not prove `docker compose down -v` safety (that command destroys volumes by design).
- Host-path bind mounts and non-Linux Docker file-sharing edge cases may differ.
- Image authorization rules (public/private/chat) are unchanged; this smoke only
  exercises owner retrieval after a public-scope upload.
- Default `docker compose exec` without `--user` is **root** and must not be used
  as proof of appuser writability.
- Public upload JSON does not expose `storage_key` (privacy/path hygiene); the
  smoke captures the on-disk filename as the storage key for volume presence.

## Forbidden commands for the normal project

```powershell
# DO NOT run against the default infra stack:
docker compose -f infra/docker-compose.yml down -v
docker volume rm infra_uploads_data
```
