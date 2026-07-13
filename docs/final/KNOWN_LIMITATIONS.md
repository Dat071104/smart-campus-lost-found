# Known Limitations

This document lists residual risks and limitations of the current submission.
They are organized by severity and context.

---

## Limitations by Area

### Deployment (Local/Dev Only — Not Production)

| Limitation | Impact | Mitigation |
|-----------|--------|-----------|
| Frontend serves production static build via nginx (non-root, port 8080) | Production-grade static serving; no Vite dev server in Compose | M3.5 resolved; nginx with SPA fallback + immutable caching |
| Reverse proxy + local TLS available via Compose `proxy` profile (Caddy, self-signed cert, CSP) | Production build removes the need for Vite HMR CSP exceptions; `script-src 'self'` is now strict. `style-src 'unsafe-inline'` retained for legitimate inline styles. | M3.5 resolved; no `unsafe-inline`/`unsafe-eval` in `script-src` for production |
| Uploads are single-host Docker named volume (not object storage) | Durable across normal container recreate when entrypoint ownership path is used; **lost** on `docker compose down -v` or volume delete | G-PERSIST-01 corrected runbook; see `docs/deploy/DURABLE_UPLOADS.md` |
| Local AI depends on host Ollama / optional hosted keys | Mode 1 or hosted assist requires explicit configuration | Mode 0 is the default; live proofs are opt-in and not the deterministic bar |

### Privacy

| Limitation | Impact | Mitigation |
|-----------|--------|-----------|
| Private fields absent from public API, but `description_public` content is not semantically audited for every possible private-marker string | A motivated user could embed PII in a masked field | Rule-based sanitizer is authoritative; the app clearly marks public/private boundary |
| Manual image redaction editor + local OCR (Tesseract) exist; no automated pixel redaction or true pixel-vision | Images marked "public" could still contain readable text if the user does not manually redact | Privacy scope gates enforce ask-user confirmation before marking an image public; manual redaction editor (user-drawn masks) available in create-draft form |
| No soft-PII detection in runtime | Some edge expressions might not match regex rules | 78 sanitizer tests cover known patterns; rule set is extensible |

### Browser / E2E

| Limitation | Impact | Mitigation |
|-----------|--------|-----------|
| Full dual-confirmation resolve/archive flow not covered by browser E2E | Browser-level proof of this path is absent | Phase 8 API/model tests cover it with 7 integration tests |
| Playwright E2E runs against host browser, not in Docker | CI/CD would need a separate browser setup | Acceptable for local demo verification |
| Deterministic full Playwright green requires **Mode 0** backend | Reusing compose with `USE_LOCAL_AI=true` fails Mode 0 affordance assertions or aborts preflight | `docs/runbooks/playwright-deterministic-mode0.md`; live suite is opt-in (`PW_LIVE_AI=1`) |
| Phase 12C Playwright global setup resets DB to E2E seed | Cannot run full E2E suite and keep demo seed | Separate compose-smoke config exists for demo-seed browser tests |

### AI

| Limitation | Impact | Mitigation |
|-----------|--------|-----------|
| Mode 1 text-AI suggest affordance is capability-gated and fail-closed | AI button is hidden if `/capabilities` returns `text_ai_suggest=false` or the request fails; no AI indicator visible in Mode 0 | Capability check runs on mount; button is hidden by default (fail-closed) and shown only after explicit server confirmation |
| AI title/rewrite/soft-PII evaluated but not runtime-approved | These features are deferred | Manual review found quality and retention blockers; documented in AI appendix |
| Hosted vision fallback chain not live-proven as Gemini success | A temporary direct Gemini availability ping returned HTTP 503; LIVE-02B fallback was not proven | Do not claim Gemini fallback or direct availability; architectural resilience remains fail-closed |
| Live Vietnamese-diacritics path proven once only | Not a multi-run reliability SLA | LIVE-01B opt-in evidence; re-run if claiming again |
| Local OCR (Tesseract) is integrated for text extraction; no true pixel-vision or AI auto-redaction | Image-based item identification is OCR-only (text from typed cards/labels); no pixel-level scene understanding | Manual redaction editor available; automated mask suggestion (M2 semi-auto) is Future/R&D |

### Tests

| Limitation | Impact | Mitigation |
|-----------|--------|-----------|
| Backend pytest targets mutate the demo database | Demo state is lost after running tests | Reseed with `demo_seed.py --reset` after pytest |
| `test_phase11*` evaluation suite | 129 tests, all passing (verified 2026-07-06) | Evaluation workstream is complete; no pre-existing failures remain |

---

## Summary of Deferred Features

| Feature | Reason for Deferral | Status |
|---------|-------------------|--------|
| Production frontend build + stricter CSP | Completed in M3.5: nginx production build, non-root, CSP script-src tightened | Resolved |
| AI title suggestion | Manual review quality blockers (D0.6) | Deferred |
| AI public rewrite | Manual review quality blockers (D0.6) | Deferred |
| AI soft-PII detection | Manual review retention/blocked items (D0.6) | Deferred |
| Automated image redaction (M2 semi-auto mask suggestion) + true pixel-vision | Out of current scope; manual redaction editor + local OCR are already integrated | Future/R&D (gated phase after M3.4) |
| Push notifications | Out of MVP scope | Future work |
| Durable background matching worker / continuous watch | Out of scope; H1 is one post-publish best-effort scan only | Do not claim continuous watch |
| Server draft autosave | Out of scope; H2 is browser-local type/category/times only | Do not claim free-text local save |
| Expiry / extension automation | Deferred until schema supports it | Future work |
| Full dual-confirmation browser E2E | Covered by Phase 8 API tests | Future E2E candidate |
