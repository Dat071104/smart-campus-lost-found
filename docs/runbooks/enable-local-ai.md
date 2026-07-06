# Runbook: enable local AI (text-AI + vision) on local host

Both AI affordances in this app (Phase 11/13T text-AI suggest, Phase 13V-F
vision suggest) are fail-closed and hidden by default. On a fresh local host
`GET /api/v1/capabilities` returns `text_ai_suggest=false, vision_suggest=false`
because `USE_LOCAL_AI` defaults to `false`. This is intentional (Mode 0 default,
see `.agent_ops/CURRENT_PHASE.md`), not a bug — you must opt in to see the AI
buttons in the UI.

Both features share one local model: **`gemma3:4b`** served by Ollama. This is
already the default in `backend/app/core/config.py` and in
`infra/docker-compose.yml` — no code change is required, only enabling it.

## 1. Install and start Ollama, pull the model

```bash
# https://ollama.com — install for your OS, then:
ollama pull gemma3:4b
ollama serve   # if not already running as a background service
```

Verify it responds:

```bash
curl http://localhost:11434/api/tags
```

## 2a. Enable it for `docker compose` (backend + frontend in containers)

`infra/docker-compose.yml` already reads these as environment overrides with
Mode-0-safe defaults (`backend` service, lines ~33-38). Set them before
`docker compose up`, e.g. in `infra/.env` (create if it doesn't exist) or your
shell:

```bash
USE_LOCAL_AI=true
LOCAL_AI_MODE=local_demo
LOCAL_AI_PROVIDER=ollama
LOCAL_AI_MODEL=gemma3:4b
LOCAL_AI_URL=http://host.docker.internal:11434
```

`LOCAL_AI_URL` defaults to `http://host.docker.internal:11434` already, which
lets the backend container reach Ollama running on your host machine — leave
it as-is unless Ollama is running somewhere else.

```bash
docker compose -f infra/docker-compose.yml up -d --force-recreate backend
```

## 2b. Enable it for a host-run backend (no Docker)

Create/edit `backend/.env` (loaded automatically via `SettingsConfigDict`):

```bash
USE_LOCAL_AI=true
LOCAL_AI_MODE=local_demo
LOCAL_AI_PROVIDER=ollama
LOCAL_AI_MODEL=gemma3:4b
LOCAL_AI_URL=http://localhost:11434
```

Restart the backend process.

## 3. Optional: OCR fallback for vision

The vision route merges a local OCR pass (Tesseract) with the vision model
output. Vision autofill still works without Tesseract installed (it falls back
to vision-only or reports `fallback`), but installing it improves the
OCR-only fallback branch:

- Windows: install Tesseract and ensure `tesseract.exe` is on `PATH`.
- Linux/macOS: `apt install tesseract-ocr` / `brew install tesseract`.

## 4. Verify

```bash
# should now return true/true instead of false/false
curl -H "Authorization: Bearer <token>" http://localhost:8000/api/v1/capabilities
```

In the browser: open `/create-post`, go to Step 2.
- Type a description with no image selected → "✨ Suggest from description" appears.
- Select/confirm an image → "✨ Suggest from photo" appears instead (the two
  buttons are mutually exclusive: text-AI is photo-less only, vision requires
  a confirmed image).

If Ollama is down or times out mid-request, both routes fail closed
(`source: "fallback"`) and the UI shows a manual-fallback error note — the
form is never mutated and publishing still works manually.
