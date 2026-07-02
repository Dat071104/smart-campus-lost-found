# AI Safety Claims and Boundaries

This document defines the allowed claims, forbidden claims, evidence sources, and runtime boundaries of AI integration in the Campus Lost & Found application.

---

## 1. Safety Boundaries Statement

> [!IMPORTANT]
> **AI does not publish content, determine matches, reveal private fields, or resolve cases.**
> The core rule-based sanitizer, deterministic masking layer, and database constraints remain the single sources of truth for application safety and privacy.

---

## 2. Allowed vs. Forbidden Claims

### Allowed Claims (Verified by Evidence)
1. **Deterministic Mode 0 Safety**: The application is fully functional, secure, and private when AI is disabled (`USE_LOCAL_AI=false`). All preview and publish paths run deterministically.
2. **Category Suggestion under Mode 1**: AI-based category suggestion is safe to run as an advisory draft creation assistant because it is isolated behind a strict deterministic parser (`category_output_parser.py`) and closed-fallback logic.
3. **Pre-Masked Model Input**: The category gateway only sends public-safe, deterministically pre-masked description text. Raw private PII is blocked before reaching the model.
4. **Diagnostic Category Mapping**: The Qwen3-4B r8 adapter has learned basic category mappings, achieving a diagnostic recovered accuracy of 93.88% on heldout evaluation data.
5. **No Model Weights in the Repository**: The repository does not store, load, or distribute any model checkpoints, weights, or training data.

### Forbidden Claims (Unsupported by Evidence)
1. **No Runtime Title/Rewrite/Soft-PII Safety**: Do NOT claim that AI title suggestion, description rewrite, or soft-PII warning features are safe for production or runtime use. Manual review (D0.6) failed these features due to locale drift, meaning drift, and retention rule violations.
2. **No Strict JSON Cleanliness**: Do NOT claim that the Qwen3-4B r8 model family produces strict-JSON outputs without wrapper text. Strict JSON evaluation failed at 0% accuracy due to trailing wrapper noise.
3. **No Safety Authority**: Do NOT claim that AI is a safety or moderation authority. It cannot bypass rule-based filters.
4. **No Production Reliability**: Do NOT claim that the local AI endpoint meets production performance, latency, or availability SLOs. It is a demo-candidate only.

---

## 3. Included vs. Excluded Feature Matrix

| Feature / Capability | Status | Governance Control / Boundary | Evidence Reference |
| --- | --- | --- | --- |
| **Category Suggestion** | **Included** (Demo only) | Strict parser, whitelisted enums, closed fallback. | [category_parser_contract.md](file:///D:/Project%20cua%20Dat/Campus_Lost&Found/docs/reports/phase11d_a/category_parser_contract.md) |
| **Deterministic Masking** | **Included** (Source of Truth) | Regex-based sanitization of phones, emails, plates, student IDs. | [test_sanitizer.py](file:///D:/Project%20cua%20Dat/Campus_Lost&Found/backend/app/tests/test_sanitizer.py) |
| **Title Suggestion** | **Excluded** (Deferred) | Hard-blocked at runtime; falls back to deterministic template. | [phase11d_d0_6_manual_review_completed.md](file:///D:/Project%20cua%20Dat/Campus_Lost&Found/docs/reports/phase11d_d/phase11d_d0_6_manual_review_completed.md) |
| **Description Rewrite** | **Excluded** (Deferred) | Hard-blocked at runtime; falls back to deterministic sanitize. | [phase11d_d0_6_manual_review_completed.md](file:///D:/Project%20cua%20Dat/Campus_Lost&Found/docs/reports/phase11d_d/phase11d_d0_6_manual_review_completed.md) |
| **Soft-PII Advisory Scan** | **Excluded** (Deferred) | Hard-blocked at runtime; falls back to deterministic check. | [phase11d_d0_6_manual_review_completed.md](file:///D:/Project%20cua%20Dat/Campus_Lost&Found/docs/reports/phase11d_d/phase11d_d0_6_manual_review_completed.md) |
| **OCR / YOLO / Image Redact**| **Excluded** (Deferred) | Not implemented. | [CURRENT_PHASE.md](file:///D:/Project%20cua%20Dat/Campus_Lost&Found/.agent_ops/CURRENT_PHASE.md) |
| **AI Matching Decision** | **Excluded** (Never Allowed) | Matching remains rule-based and deterministic. | [PROJECT_CONTEXT_CARD.md](file:///D:/Project%20cua%20Dat/Campus_Lost&Found/.agent_ops/PROJECT_CONTEXT_CARD.md) |

---

## 4. Evidence Sources per Allowed Claim

- **Claim 1 (Mode 0 Safety)**: Proven by 78 sanitizer unit tests passing with `USE_LOCAL_AI=false` and 6 new drift containment tests demonstrating that public previews are purely deterministic.
- **Claim 2 (Category Gateway Fallback)**: Proven by 29 unit tests in `test_category_output_parser.py`, `test_local_ai_category_gateway.py`, and `test_posts_local_ai_adoption.py`.
- **Claim 3 (Pre-Masked Input)**: Enforced inside `_resolve_category_for_draft()` and `suggest_category_ai()` by checking `contains_raw_pii(...)` and only passing sanitized text.
- **Claim 4 (Diagnostic Accuracy)**: Documented in the external experiment report `qwen3_4b_r8_experiment_report.md` showing a 93.88% recovered validation accuracy on the 49 heldout examples.
- **Claim 5 (No Weight Leakage)**: Proved by git commands showing zero weights or local model artifacts in the repository index or staging directory.

---

## 5. Strategic Trade-offs

### Benefits
- **Risk Mitigation**: Separating demo features from core runtime code ensures that model failures (such as timeouts or hallucinated text) cannot compromise user safety or data privacy.
- **Academic Compliance**: Keeps the compulsory local AI workstream active for grading/evaluation while maintaining a production-safe deployment profile.

### Costs
- **Reduced AI Utility**: Surfacing only category suggestion means that title formatting and description rewrites must be performed manually by the user, slowing down content creation slightly.
- **Parser Engineering overhead**: Enforcing a strict parser requires ongoing template maintenance as models or APIs are updated.

### Risks
- **Model Drift**: If the local AI engine (Ollama) is updated, response formats may change, triggering fallback. This is handled gracefully by keeping the post in `other`, but it reduces category-inference coverage.
- **Demo Disruption**: If the local model is not running, the demo will revert to Scenario A (deterministic) behavior silently.

### Time Horizon
- **Immediate**: Mode 0 is locked as default. Mode 1 is available only for category suggestion.
- **Phase 12**: Defer any potential rewrite or title suggestion integration until prompts are restructured to address the manual review blockers.
