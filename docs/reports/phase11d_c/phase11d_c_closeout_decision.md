# Phase 11D-C Closeout Decision

**Date:** 2026-07-01
**Phase:** 11D-C3-4 (final iteration)
**Decision:** CLOSE — Pass gate achieved for priority tasks

---

## Summary

After three prompt-only evaluation iterations against `qwen3:4b` via Ollama 0.30.11:

| Iteration | Schema Violations | Fallback | Unsafe Output | Pass Gate |
|-----------|-----------------:|--------:|--------------:|:---------:|
| C3-2 (baseline) | 15 | 15 | 0 (hidden) | False |
| C3-3 (structured output) | 0 | 3 | 3 | False |
| C3-4 (safe-input + masked-id guards) | 0 | **0** | **0** | **True** |

---

## C3-4 Passes Eval Gate

C3-4 passes the evaluation gate for the 15 priority cases across three tasks:
- **detect_soft_pii**: 5/5 accepted
- **rewrite_public_post**: 5/5 accepted
- **suggest_title**: 5/5 accepted

All automatic metrics are zero: schema violations, timeout, fallback, PII leak, unsafe output, hallucinated facts.

---

## C3-4 Is Sufficient to Open Phase 11D-D Planning

The pass gate result supports opening **Phase 11D-D planning** for deterministic pre-mask, fallback gate, and demo-candidate assist workflow design.

---

## C3-4 Is NOT Sufficient for Runtime Integration

Direct AI integration into publish flow is **not approved** by this result. The following conditions remain mandatory for any runtime use:

1. **Feature flag**: MUST be behind `USE_LOCAL_AI=false` / `LOCAL_AI_MODE=disabled` by default
2. **Deterministic pre-mask**: Input MUST be sanitized before reaching the model
3. **Post-check evaluator**: Model output MUST be validated by deterministic safety checks
4. **Timeout**: MUST have bounded timeout with deterministic fallback
5. **Fallback**: On any failure (schema, PII, unsafe, hallucination, timeout) the system MUST fall back to deterministic behavior
6. **User preview**: AI-suggested content MUST be previewed by the user before publication
7. **No self-publishing**: AI MUST NOT publish content without explicit user confirmation

---

## Demo-Candidate Assist Tasks (behind gates)

| Task | Status | Condition |
|------|--------|-----------|
| `detect_soft_pii` | Demo-candidate | Advisory only; deterministic scanner remains source of truth |
| `suggest_title` | Demo-candidate | User must preview and confirm title |
| `rewrite_public_post` | Demo-candidate | User must preview and confirm; meaning preservation still needs human review |

---

## Deferred Tasks

| Task | Reason |
|------|--------|
| `explain_match_reason` | Not evaluated in C3-4 priority scope; separate safety boundary |
| `suggest_safe_verification_question` | Not evaluated in C3-4 priority scope |
| `admin_report_summary` | Not evaluated in C3-4 priority scope; optional task |

---

## Safety Wording

The Qwen3-4B r8 adapter is a demo candidate for category suggestion behind deterministic parsing and fallback. It is not a strict-JSON-clean final model and is not a safety authority.
