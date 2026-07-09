# Two Demo Profiles: Public Mode 3 (DeepSeek) vs Demo 2 (Gemma-local, Privacy-Max)

This runbook documents both AI demo profiles available in this repository. Both profiles
enable the AI affordances (`text_ai_suggest`, `vision_suggest`) in the UI, but they differ
in which backend provider serves the AI inference and whether any data leaves your machine.

## Prerequisite (both profiles)

- Docker Compose and PostgreSQL running (`docker compose -f infra/docker-compose.yml up -d`)
- A user account with a valid JWT token

---

## Profile 1: Public Mode 3 (DeepSeek)

**Egress:** External network calls to `api.deepseek.com` (requires internet + API key).
**Privacy guarantee:** Text-only. Image pixels NEVER leave the server (vision uses local OCR first).

### Step 1 — Set environment

Create or edit `infra/.env`:

```ini
# ── Profile 1: Public Mode 3 (DeepSeek) ──────────────────────────────────────
USE_LOCAL_AI=true
LOCAL_AI_MODE=internal_server
LOCAL_AI_PROVIDER=deepseek
LOCAL_AI_MODEL=deepseek-v4-flash
LOCAL_AI_URL=https://api.deepseek.com
DEEPSEEK_API_KEY=sk-<your-actual-deepseek-key>

# Governance (recommended for production-like behavior)
AI_QUOTA_ENABLED=true
AI_QUOTA_PER_USER_DAILY=20
AI_BUDGET_DAILY_CEILING=1000
AI_IP_RATE_LIMIT=30/minute
AI_STORE_BACKEND=db
```

Or export the variables in your shell before `docker compose up`:

```bash
export USE_LOCAL_AI=true
export LOCAL_AI_MODE=internal_server
export LOCAL_AI_PROVIDER=deepseek
export LOCAL_AI_MODEL=deepseek-v4-flash
export LOCAL_AI_URL=https://api.deepseek.com
export DEEPSEEK_API_KEY="sk-<your-actual-deepseek-key>"
```

### Hosted-hybrid vision order (Stage F-prep wiring)

Repo runtime can now route hosted hybrid as:

- Text: `DeepSeek v4 flash` primary (via `AI_TEXT_*` / DeepSeek key).
- Vision: `GLM-4.6V-Flash` primary → `Gemini 2.5 Flash-Lite` fallback →
  local `gemma3:4b` final (via `AI_VISION_*` + `AI_VISION_FALLBACK_*` +
  `LOCAL_AI_*`).

Example vars (place real keys only in shell env or an ignored local env file):

```ini
AI_TEXT_PROVIDER=deepseek
AI_TEXT_MODEL=deepseek-v4-flash
AI_TEXT_URL=https://api.deepseek.com
AI_VISION_PROVIDER=glm
AI_VISION_MODEL=glm-4.6v-flash
AI_VISION_URL=https://api.z.ai/api/paas/v4
AI_VISION_FALLBACK_PROVIDER=gemini
AI_VISION_FALLBACK_MODEL=gemini-2.5-flash-lite
AI_VISION_FALLBACK_URL=https://generativelanguage.googleapis.com/v1beta
DEEPSEEK_API_KEY=<local-only>
ZAI_API_KEY=<local-only>
GEMINI_API_KEY=<local-only>
AI_EGRESS_ALLOWED_HOSTS=api.deepseek.com,api.z.ai,generativelanguage.googleapis.com
```

GLM key pool note:

- Keep 3 separate Z.AI/GLM API keys available for demo/testing if provider
  terms allow it.
- The expected quota shape is low: each key has roughly `10 RPM` and `20 RPD`.
- The backend does not currently auto-rotate GLM keys.
- Put only the active key into the runtime environment.
- Keep the other 2 keys outside the repo and rotate manually between demo/test
  runs if the active key nears quota.
- Do not use key pools to bypass provider policy or abuse limits.
- Do not commit real keys, local key files, screenshots containing keys, or
  pasted key notes.

Honesty boundary:

- Wiring + mocked unit tests exist. Live hosted proof still requires real keys
  and an explicit operator-run smoke (`PW_LIVE_AI=1` on the opt-in Playwright
  scaffold). Do not claim Stage F complete until that live run succeeds.

### Step 2 — Start the stack

```bash
cd infra
docker compose up -d --build
```

> **Note:** The backend environment block in `docker-compose.yml` already lists all
> these variables with Mode-0-safe defaults, so you only need to set the ones you
> are overriding. Docker Compose reads `.env` automatically from `infra/.env`.

### Step 3 — Verify

```bash
# Get a token
TOKEN=$(curl -s -X POST http://localhost:8000/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"demo-admin@example.com","password":"DemoPassword123!"}' \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['access_token'])")

# Capabilities should show both flags as true
curl -s -H "Authorization: Bearer $TOKEN" \
  http://localhost:8000/api/v1/capabilities
# → {"text_ai_suggest":true,"vision_suggest":true}

# Test a text-AI suggestion
curl -s -X POST http://localhost:8000/api/v1/text-ai/suggest \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"description":"Found a blue wallet near the library entrance."}'
# → {"ok":true,"category":"wallet","source":"ai",...}  (if quota allows)
```

### Profile 1 characteristics

| Aspect | Behavior |
|---|---|
| Provider | DeepSeek (external API) |
| Egress | `https://api.deepseek.com/chat/completions` |
| Model | `deepseek-v4-flash` (text-only) |
| Vision | Local OCR → text prompt → DeepSeek. No pixel egress. |
| Cost | Real API cost per call |
| Internet required | Yes (to reach DeepSeek API) |
| Governance | Quota + budget + IP rate-limit active |

---

## Profile 2: Demo 2 (Gemma-local, Privacy-Max)

**Egress:** NONE. All AI inference runs locally on your machine.
**Privacy guarantee:** Zero external network calls. Image pixels and description text
never leave localhost.

### Step 1 — Install and start Ollama

```bash
# Install from https://ollama.com, then:
ollama pull gemma3:4b
ollama serve   # if not already running as a background service
```

Verify it responds:
```bash
curl http://localhost:11434/api/tags
```

### Step 2 — Set environment

Create or edit `infra/.env`:

```ini
# ── Profile 2: Demo 2 (Gemma-local, Privacy-Max) ────────────────────────────
USE_LOCAL_AI=true
LOCAL_AI_MODE=local_demo
LOCAL_AI_PROVIDER=ollama
LOCAL_AI_MODEL=gemma3:4b
LOCAL_AI_URL=http://host.docker.internal:11434

# DeepSeek key must be empty — no external provider allowed
DEEPSEEK_API_KEY=

# Governance can be relaxed for local demo
AI_QUOTA_ENABLED=false
AI_STORE_BACKEND=db
```

Or via shell exports:

```bash
export USE_LOCAL_AI=true
export LOCAL_AI_MODE=local_demo
export LOCAL_AI_PROVIDER=ollama
export LOCAL_AI_MODEL=gemma3:4b
export LOCAL_AI_URL=http://host.docker.internal:11434
export DEEPSEEK_API_KEY=""
export AI_QUOTA_ENABLED=false
```

> **⚠️ CRITICAL:** `DEEPSEEK_API_KEY` MUST be empty (or unset) in this profile.
> If a real key is present and the code somehow routes to the DeepSeek provider,
> calls WILL go to `api.deepseek.com`. The provider selection is deterministic
> (`LOCAL_AI_PROVIDER=ollama`), but the safest practice is to leave the key
> empty so `DeepSeekProvider` fails closed even if misconfigured.

### Step 3 — Start the stack

```bash
cd infra
docker compose up -d --build
```

### Step 4 — Verify

```bash
# Capabilities should show both flags as true
curl -s -H "Authorization: Bearer $TOKEN" \
  http://localhost:8000/api/v1/capabilities
# → {"text_ai_suggest":true,"vision_suggest":true}

# Test a text-AI suggestion
curl -s -X POST http://localhost:8000/api/v1/text-ai/suggest \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"description":"Found a blue wallet near the library entrance."}'
# → {"ok":true,"category":"wallet","source":"ai",...}  (if Ollama is running)

# Confirm NO external calls are made — all logs show localhost:
curl -s http://localhost:8000/api/v1/health/ready
# → {"status":"ok","database":"ok","store_backend":"db","redis":"not_configured"}
```

### Profile 2 characteristics

| Aspect | Behavior |
|---|---|
| Provider | Ollama (local) |
| Egress | **None** — `http://localhost:11434` or `http://host.docker.internal:11434` |
| Model | `gemma3:4b` (runs on CPU/GPU on your machine) |
| Vision | Local Ollama vision + local OCR. No pixel egress. |
| Cost | Free (your own compute) |
| Internet required | No (after Ollama model is downloaded) |
| Governance | Disabled by default (can be enabled via `AI_QUOTA_ENABLED=true`) |

---

## Switching Profiles

To switch profiles, stop the stack, update your `.env` variables, and restart:

```bash
cd infra
docker compose down
# edit .env or unset/export new vars
docker compose up -d --build
```

Both profiles use the same frontend and the same `/capabilities` contract.
The UI does not display the provider name — only the boolean flags
(`text_ai_suggest` and `vision_suggest`) are visible to users.

---

## Troubleshooting

| Symptom | Profile | Likely fix |
|---|---|---|
| `source: "disabled"` in AI response | Both | Verify `USE_LOCAL_AI=true` is set |
| `source: "fallback"` | Profile 2 | Ollama not running; run `ollama serve` |
| HTTP 502 / connection refused | Profile 2 | `LOCAL_AI_URL` points to wrong host; use `http://host.docker.internal:11434` for compose |
| HTTP 401 on `/capabilities` | Both | Token expired; re-login |
| Budget breaker open | Profile 1 | `AI_BUDGET_DAILY_CEILING` exceeded; wait for UTC reset or increase ceiling |
