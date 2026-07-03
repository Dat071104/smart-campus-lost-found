# AI Evidence Appendix

## Core Claim

**The submitted build runs safely without AI. Local demo mode provides category
assistance behind deterministic parsing and fallback.**

---

## Product Modes

| Mode | `USE_LOCAL_AI` | Runtime AI | Demo Surface |
|------|----------------|------------|--------------|
| 0 — Core Safe Mode | `false` (default) | None. All app behavior is deterministic. | Full app without AI dependency. |
| 1 — Local AI Demo | `true` | Category suggestion only. | Backend API path behind gateway/parser/fallback. No frontend UI indicator. |
| 2 — Future Server/Vision | N/A | Not implemented. | Not in this submission. |

---

## Included AI Features (Phase 11D Verified)

### Phase 11A — Local AI Gateway and Safety Baseline

- `LocalAIGateway` with configurable provider (Ollama), model, timeout.
- Deterministic fallback: timeout, malformed output, parser failure all return
  `mode=fallback, source=disabled` with an empty category list.
- Gateway is only active when `USE_LOCAL_AI=true` and `LOCAL_AI_MODE=local_demo`.

### Phase 11D-B — Category Parser and Gateway Adoption

- Strict JSON parser with recovery. Parses `{"categories": ["cat1", "cat2"]}`.
- Whitelist validation: only known `PostCategory` enum values are accepted.
- Tested in `test_phase11.py` — 29 category/adoption tests.

### Phase 11D-C — Prompt-Only Evaluation (Evidence Only)

Three tasks were evaluated with external models (Qwen2.5:7b):

| Task | C3 Pass | C3-4 (Masked PII) Pass | Manual Review Pass | Runtime Approved |
|------|---------|----------------------|-------------------|-----------------|
| `suggest_title` | Yes | Yes | **No** — quality and retention blockers | **No** |
| `rewrite_public_post` | Yes | Yes | **No** — quality and retention blockers | **No** |
| `detect_soft_pii` | Yes | Yes | **No** — 1 blocked (raw handle echo), 8 need revision | **No** |

**Conclusion**: Automatic evaluation metrics (C3/C3-4) are not sufficient for
runtime approval. D0.6 manual review identified safety and quality blockers.
These features remain **deferred**.

### Phase 11D-A — Category QLoRA Evidence

- Qwen3-4B with LoRA rank 8 trained on category data.
- Strict JSON enforcement failed (0/49 exact matches), but deterministic parser
  recovery reached 46/49 (93.88%).
- **No model artifacts, adapters, or checkpoints are in the repository.**
- This is academic/demo evidence, not runtime deployment approval.

---

## Excluded AI Features

The following are **not** part of this submission:

- AI moderation, AI matching authority, AI safety decisions.
- AI title or rewrite in the publish/preview runtime path.
- AI soft-PII detection in the publish/preview runtime path.
- OCR, image redaction, or Lite Vision.
- AI automated case resolution or user matching.

---

## Safety Boundaries

| Boundary | Enforced By | Evidence |
|----------|------------|----------|
| No AI in public preview/publish | Sanitizer deterministic only since Phase 11D-D1 | Phase 11D-D1 containment tests |
| AI output cannot skip sanitizer | Gateway output goes through same deterministic parser | Phase 11B/11D-B tests |
| Timeout/fallback for gateway | `local_ai_timeout` and `timeout_ms` | Phase 11A tests |
| Mode 0 works without AI | `USE_LOCAL_AI=false` available | Phase 12C E2E, Phase 12D seed, Phase 13B/13C smoke |
| No frontend AI indicator | Grepped zero frontend matches for Mode 1 UI | Phase 12C documentation |

---

## Test Summary

| Test Suite | Count | Status |
|-----------|-------|--------|
| Sanitizer unit tests | 78 | Pass |
| Category/adoption tests | 29 | Pass |
| Eval tests | 31 | Pass |
| Phase 12A admin tests | 5 | Pass |
| Phase 12B privacy tests | 12 | Pass |
| Phase 12C Playwright E2E | 18 | Pass |
| Phase 13B/13C compose smoke | 3 | Pass |

Pre-existing `test_phase11.py` failures (local AI evaluation workstream) were
confirmed unrelated to runtime behavior via git stash comparison and are not
claimed fixed.

---

## Key Documentation References

- `docs/reports/phase11d_d/PHASE11D_FINAL_SUMMARY.md` — Phase 11D closeout
- `docs/reports/phase11d_d/AI_SAFETY_CLAIMS.md` — Allowed and forbidden claims
- `docs/reports/phase11d_d/AI_EVALUATION_LIMITATIONS.md` — Evaluation limits
- `docs/demo/AI_MODE_DEMO_SCRIPT.md` — Mode 1 backend-only demo script
