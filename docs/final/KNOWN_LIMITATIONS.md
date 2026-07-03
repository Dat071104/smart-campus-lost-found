# Known Limitations

This document lists residual risks and limitations of the current submission.
They are organized by severity and context.

---

## Limitations by Area

### Deployment (Local/Dev Only — Not Production)

| Limitation | Impact | Mitigation |
|-----------|--------|-----------|
| Frontend runs Vite dev server | Not performance-optimized; no code minification in dev mode | Acceptable for demo; production path deferred |
| No reverse proxy (nginx/Caddy) | No SSL/TLS, no load balancing, no static file serving | Out of MVP scope; documented |
| No persistent upload volume | Uploads lost on container recreate | Documented; production would mount a host volume |
| Local AI depends on host Ollama | Mode 1 requires a separately running service | Mode 0 is the default; Mode 1 is demo-only |

### Privacy

| Limitation | Impact | Mitigation |
|-----------|--------|-----------|
| Private fields absent from public API, but `description_public` content is not semantically audited for every possible private-marker string | A motivated user could embed PII in a masked field | Rule-based sanitizer is authoritative; the app clearly marks public/private boundary |
| No image pixel redaction or OCR | Images marked "public" could contain readable text | Privacy scope gates enforce ask-user confirmation before marking an image public |
| No soft-PII detection in runtime | Some edge expressions might not match regex rules | 78 sanitizer tests cover known patterns; rule set is extensible |

### Browser / E2E

| Limitation | Impact | Mitigation |
|-----------|--------|-----------|
| Full dual-confirmation resolve/archive flow not covered by browser E2E | Browser-level proof of this path is absent | Phase 8 API/model tests cover it with 7 integration tests |
| Playwright E2E runs against host browser, not in Docker | CI/CD would need a separate browser setup | Acceptable for local demo verification |
| Phase 12C Playwright global setup resets DB to E2E seed | Cannot run full E2E suite and keep demo seed | Separate compose-smoke config exists for demo-seed browser tests |

### AI

| Limitation | Impact | Mitigation |
|-----------|--------|-----------|
| Mode 1 (category suggestion) has no frontend UI | No browser-visible AI indicator exists | Mode 1 is backend-only; documented in AI appendix |
| AI title/rewrite/soft-PII evaluated but not runtime-approved | These features are deferred | Manual review found quality and retention blockers; documented in AI appendix |
| No vision/OCR/Lite Vision | Image-based item identification is not available | Future work candidate (Phase 13V) |

### Tests

| Limitation | Impact | Mitigation |
|-----------|--------|-----------|
| Backend pytest targets mutate the demo database | Demo state is lost after running tests | Reseed with `demo_seed.py --reset` after pytest |
| Pre-existing `test_phase11.py` failures | 6 failures in Local AI evaluation workstream | Confirmed unrelated to runtime behavior; not claimed fixed |

---

## Summary of Deferred Features

| Feature | Reason for Deferral | Status |
|---------|-------------------|--------|
| Production deployment (nginx, SSL) | Out of MVP scope | Future work |
| AI title suggestion | Manual review quality blockers (D0.6) | Deferred |
| AI public rewrite | Manual review quality blockers (D0.6) | Deferred |
| AI soft-PII detection | Manual review retention/blocked items (D0.6) | Deferred |
| Lite Vision / OCR / image redaction | Out of current scope | Future work (Phase 13V) |
| Push notifications | Out of MVP scope | Future work |
| Expiry / extension automation | Deferred until schema supports it | Future work |
| Full dual-confirmation browser E2E | Covered by Phase 8 API tests | Future E2E candidate |
