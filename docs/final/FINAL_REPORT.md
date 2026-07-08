# Campus Lost & Found — Final Report

## Project Summary

Campus Lost & Found is a privacy-first web application for managing lost and
found items on a university campus. Users create drafts, preview public-safe
output, publish posts, search/filter the feed, review match candidates, chat
with the correct participants, confirm returns, and use admin moderation flows.

The application does not depend on AI. Rule-based sanitization and public/private
field separation are the authoritative safety boundary.

---

## Product Modes

| Mode | Name | Runtime AI Dependency | Status |
|------|------|----------------------|--------|
| 0 | Core Safe Mode | None — full deterministic app | Default and verified |
| 1 | Local AI Demo Mode | Optional Ollama/gateway for category suggestion only | Demo candidate only |
| 2 | Future Server/Vision AI | Not implemented | Out of MVP scope |

---

## Core App Capabilities

| Capability | Evidence Phase | Status |
|-----------|---------------|--------|
| Auth (login, role, locale, JWT) | Phase 02, verified Phase 12B | Verified |
| Smart form / draft post | Phase 03, verified Phase 12C | Verified |
| Rule-based privacy sanitizer | Phase 04, verified Phase 12B | Verified |
| Preview/publish with preview-token gate | Phase 04, verified Phase 12B | Verified |
| Public feed, search, filter, pagination | Phase 05, verified Phase 12C | Verified |
| Match candidate generation & scoring | Phase 06, verified Phase 12C | Verified |
| Match creation, chat, notifications | Phase 07, verified Phase 12C | Verified |
| Dual confirmation / auto archive | Phase 08, API/model tests | Verified |
| Image upload & privacy scoping | Phase 09, verified Phase 12B | Verified |
| Semantic matching with pgvector | Phase 10, verified | Verified |
| Admin report queue, hide/restore/dismiss | Phase 12A, verified Phase 12C | Verified |
| Security/privacy audit (12 boundaries) | Phase 12B, 12 tests | Verified |
| Playwright E2E (18 browser tests) | Phase 12C, 18/18 pass | Verified |
| Demo seed/playbook (deterministic reset) | Phase 12D, verified | Verified |
| Docker Compose local readiness | Phase 13A, verified | Verified |
| Production-like smoke (fresh compose) | Phase 13B, verified | Verified |

---

## Local AI (Mode 1)

Scope and limitations (detailed in `AI_EVIDENCE_APPENDIX.md`):

- **Allowed runtime behavior**: Category suggestion only, behind
  `LocalAIGateway`, deterministic parser, whitelist, timeout, and fallback.
- **Evaluated but NOT runtime-approved**: `suggest_title`, `rewrite_public_post`,
  `detect_soft_pii` were evaluated (Phase 11D-C) but blocked at D0.6 manual review
  due to quality and retention blockers.
- **No AI authority**: AI does not publish posts, moderate content, match users,
  resolve cases, reveal private fields, or make safety decisions.
- **Default**: `USE_LOCAL_AI=false` (Mode 0). Mode 1 must be explicitly configured.

---

## Security and Privacy Summary

Detailed in `SECURITY_PRIVACY_APPENDIX.md`:

- Public API responses do not return `description_private`, `raw_form_json_private`,
  or raw `location_text` (verified by Phase 12B tests and Phase 13B/13C API probe).
- Non-owners cannot access private post data, chat outside their conversation, or
  escalate privileges (verified by 12 dedicated integration tests).
- Private fields are stored server-side and never sent to the client in public
  responses.
- Admin endpoints require `admin` role.
- Image uploads enforce size limits and privacy scope gates.

Known limitation: private field absence from public responses is verified, but
perfect semantic stripping of every possible private-marker string inside
`description_public` is not independently proven.

---

## Deployment Readiness

Detailed in `DEPLOYMENT_APPENDIX.md`:

- Docker Compose path is verified for local/demo use.
- Fresh compose lifecycle: `down → up --build → DB ready → backend healthy →
  frontend reachable → migrations → demo seed → API probe → browser smoke`.
- Three services: PostgreSQL/pgvector, FastAPI backend, Vite frontend (dev server).
- Demo seed provides deterministic reset: 4 users, 5 posts, match/chat/report paths.

---

## Included / Excluded / Future Work

### Included in This Submission

- Full web application with all core capabilities listed above.
- Rule-based PII sanitizer and preview/publish gate.
- Deterministic matching (weighted scoring + hybrid semantic).
- Bilingual UI (VI/EN).
- Admin moderation surface.
- Playwright E2E tests (18 passing).
- Deterministic demo seed and rollback playbook.
- Docker Compose local readiness with health checks and documentation.
- AI evidence package (Phase 11D) with safety claims, limitations, and test summary.

### Excluded from This Submission

- Production frontend static build with nginx same-origin API proxy (shipped in M3.5; Caddy reverse proxy + local TLS via `--profile proxy` are available and verified). CSP (`script-src 'self'`, no `unsafe-inline`/`unsafe-eval`) is shipped in the proxy profile (commit `0f2f31c`).
- AI rewrite, title suggestion, or soft-PII detection in runtime.
- Automated pixel redaction, AI auto-redaction, or true pixel-vision (manual image redaction editor + local Tesseract OCR are integrated; automated mask suggestion is Future/R&D).
- AI moderation, AI matching authority, or AI safety decisions.
- Push notifications, native mobile apps.
- Expiry automation.
- Full dual-confirmation resolve/archive browser E2E (covered by Phase 8 tests).

### Future Work Candidates

- Production frontend build with nginx serving path.
- Persistent upload volume management.
- Lite Vision (Phase 13V) with private-image-only, user-confirmed flow.
- Expiry/extension automation.
- Full dual-confirmation resolve/archive browser E2E.
