# Submission Checklist

Use this checklist to verify completeness before submission.

## Source Code & Documentation

- [ ] Repository cloned and on `main` branch
- [ ] Latest commit is Phase 13C (final submission package)
- [ ] All `.agent_ops/`, `ai-agent-workspace-pack/`, uploads, caches, dist,
      node_modules excluded from staging
- [ ] No model artifacts (`.gguf`, `.safetensors`, `.bin`, `.pt`, `.pth`, etc.)
      in the repository
- [ ] No secrets (`.env`, `api_key`, `private_key`, `credentials`) tracked
- [ ] `AGENTS.md` at root with repo layout and phase discipline
- [ ] `README.md` with current status and documentation map
- [ ] `.env.example` with all supported variables (no real secrets)
- [ ] `.gitignore` with standard Python/Node/OS/editor patterns

## Core App

- [ ] Backend builds: `pip install .` succeeds
- [ ] Frontend builds: `npm run build` succeeds
- [ ] Alembic migrations run: `alembic upgrade head` succeeds
- [ ] Targeted backend tests pass: `pytest app/tests/test_phase12_admin.py
      app/tests/test_phase12_security_privacy.py -q` — 17 passed
- [ ] Demo seed reset works: `scripts/demo_seed.py --reset`
- [ ] API probe passes: login, feed (5 posts), detail (private fields absent),
      admin queue (1 open report)
- [ ] Frontend Playwright smoke passes (compose-safe config)

## Docker Compose

- [ ] `docker compose -f infra/docker-compose.yml config` validates
- [ ] `docker compose -f infra/docker-compose.yml up -d --build` starts all
      services
- [ ] DB is healthy (`pg_isready`)
- [ ] Backend is healthy (`/api/v1/health` returns 200)
- [ ] Frontend is reachable (HTTP 200 on port 8080)
- [ ] Migrations run inside container
- [ ] Demo seed runs inside container

## AI Claims

- [ ] Core Safe Mode (Mode 0) works without AI — verified
- [ ] Local AI demo (Mode 1) is category suggestion only — documented
- [ ] No AI moderation, matching authority, or safety decisions claimed
- [ ] AI title/rewrite/soft-PII are documented as deferred
- [ ] Vision/OCR claims are accurate: local OCR (Tesseract) + manual image redaction editor only; no automated pixel redaction or true pixel-vision claimed
- [ ] Gemini fallback / Gemini direct availability are **not** claimed as live-proven
- [x] LIVE-01B Vietnamese diacritics — **optional live proof, not a CI/result gate**:
      claimed only if re-run with `PW_LIVE_AI=1` and recorded as a one-time opt-in
      pass (Stage G session: proven once). Leaving this unchecked is intentional
      when the operator is not re-demonstrating live AI; do not treat unchecked as
      a product defect.
- [ ] Normal UI does not expose provider/model product names
- [ ] AI evidence appendix distinguishes included/excluded/future

## Security & Privacy

- [ ] 10 privacy boundaries verified by Phase 12B tests
- [ ] Public API responses do not leak private fields
- [ ] Auth/role guards verified
- [ ] Limitations documented (no semantic-strip proof, no automated pixel redaction)

## Final Docs

- [ ] `docs/final/FINAL_REPORT.md` — executive summary with evidence map + Stage G claim lock
- [ ] `docs/final/FINAL_DEMO_SCRIPT.md` — repeatable walkthrough (H1/H2 truthful wording)
- [ ] `docs/final/AI_EVIDENCE_APPENDIX.md` — AI claims and limits
- [ ] `docs/final/SECURITY_PRIVACY_APPENDIX.md` — privacy boundaries
- [ ] `docs/final/DEPLOYMENT_APPENDIX.md` — Docker Compose path + named-volume uploads
- [ ] `docs/final/KNOWN_LIMITATIONS.md` — residual risks (Mode 0 E2E, Gemini unproven, uploads)
- [ ] `docs/final/SUBMISSION_CHECKLIST.md` — this checklist
- [ ] `docs/runbooks/playwright-deterministic-mode0.md` — Mode 0 Playwright bar
- [ ] `docs/deploy/G_PERSIST_01_UPLOAD_RECREATION_SMOKE.md` — corrected uploads proof
- [ ] `docs/reports/phase13/phase13c_final_submission_report.md` — phase report
- [ ] Demo/rollback playbooks in `docs/demo/`
- [ ] Phase 12/13 reports in `docs/reports/`
- [ ] Local claim lock (never stage): `.agent_ops/final_stage_before_packaging/CLAIM_LOCK.md`
