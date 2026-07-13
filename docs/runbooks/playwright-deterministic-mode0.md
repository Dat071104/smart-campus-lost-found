# Playwright deterministic suite — Mode 0 backend

## Why this exists

Deterministic E2E asserts **Mode 0 fail-closed UI**: AI assistant shell and
suggest affordances stay hidden when the backend reports AI capabilities off
(for example `22-assistant-shell` capability gate, `17-mode0-strict-first-paint`).

If Playwright **reuses** a Docker Compose backend started with
`USE_LOCAL_AI=true`, those assertions fail even though product code is correct.

Live hosted smoke (`e2e/28-ai-live-hosted-smoke.spec.ts`) is **opt-in** and
separate (`PW_LIVE_AI=1`).

## Intended deterministic command

From `frontend/` (PowerShell):

```powershell
# Ensure live flags are unset
Remove-Item Env:PW_LIVE_AI -ErrorAction SilentlyContinue
Remove-Item Env:PW_LIVE_AI_VISION_FALLBACK -ErrorAction SilentlyContinue

# If compose backend holds :8000 with AI on, stop it so host Mode 0 can bind
# (or so reuse is against a Mode 0 process only):
# docker compose -p infra -f ../infra/docker-compose.yml stop backend

npm run e2e:deterministic
# equivalent: npm run e2e
```

Playwright will:

1. Prefer reusing a healthy server on `:8000` when not in CI (unless
   `PW_REUSE_BACKEND=0`).
2. If it **starts** host uvicorn, it forces `USE_LOCAL_AI=false` and
   `LOCAL_AI_MODE=disabled`.
3. **Global setup preflight** (after DB seed) logs in as `e2e-admin` and
   requires `GET /api/v1/capabilities` → both AI flags `false`.
   If AI is on, the suite **aborts before tests** with a fix message.

## Force host Mode 0 (no reuse)

```powershell
$env:PW_REUSE_BACKEND = "0"
# free port 8000 first if something else is listening
npm run e2e:deterministic
```

## Opt-in live suite (not Mode 0)

```powershell
# Backend must already run with hosted keys / AI enabled (compose preferred)
$env:PW_LIVE_AI = "1"
npm run e2e -- e2e/28-ai-live-hosted-smoke.spec.ts
Remove-Item Env:PW_LIVE_AI
```

Live runs skip the Mode 0 preflight. Do not treat live results as the
deterministic green bar.

## Operator overrides (local only)

| Variable | Effect |
| --- | --- |
| `PW_LIVE_AI=1` | Skip Mode 0 preflight; opt-in live specs may run |
| `PW_SKIP_MODE0_PREFLIGHT=1` | Skip preflight without live (not for CI) |
| `PW_REUSE_BACKEND=0` | Do not reuse existing :8000; start host Mode 0 uvicorn |
| `PW_API_BASE_URL` | Override API base (default `http://127.0.0.1:8000`) |

## Related specs (Mode 0 sensitive)

- `e2e/17-mode0-strict-first-paint.spec.ts`
- `e2e/16-mode0-first-paint.spec.ts`
- `e2e/11-text-ai-fill.spec.ts` (direct API disabled source)
- `e2e/20-vision-fill.spec.ts` (direct API disabled source)
- `e2e/22-assistant-shell.spec.ts` (shell absent without capability mock)
