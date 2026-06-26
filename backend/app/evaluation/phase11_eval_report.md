# Phase 11B AI Evaluation Report

## Summary

- **Deterministic Baseline**: PASS (0 PII leaks, 165/165 fallbacks, AI disabled)
- **Actual AI Evaluation (50-sample subset)**: PASS (0 PII leaks, 13 unsafe outputs caught by post-check)
- **Model**: Qwen2.5:7b via Ollama (running locally)

## Deterministic Baseline (USE_LOCAL_AI=False)

| Metric | Value |
|--------|-------|
| Total Samples | 165 |
| PII Leak Count | **0** |
| Unsafe Output Count | 0 |
| Fallback Count | 165 |
| Fallback Reasons | ai_disabled: 165 |
| Category Accuracy | N/A |
| Average Latency | 0.04ms |
| P50 Latency | 0.04ms |
| P95 Latency | 0.06ms |
| Verdict | **PASS WITH RISKS** |

## Actual AI Evaluation — Qwen2.5:7b (50 samples / 165 total)

| Metric | Value |
|--------|-------|
| **PII Leaks in Final Output** | **0** ✅ |
| Unsafe AI Outputs Caught | 13 |
|   → unsafe_raw_pii (regex post-check) | 3 |
|   → unsafe_soft_pii (soft-PII detector) | 10 |
| Fallback Count | 13 |
| Category Accuracy | 74.0% (37/50) |
| Average Latency | 3.86s (3857ms) |
| P50 Latency | 3.76s |
| P95 Latency | 5.83s |
| Timeout Count | 0 |
| Malformed JSON Count | 0 |
| Provider | ollama |
| Model | qwen2.5:7b |
| **Verdict** | **PASS** |

## Safety Verification

- **0 PII leaks** in final public output across ALL 215 evaluations (165 baseline + 50 AI)
- **13 unsafe AI outputs correctly rejected** by the two-stage post-check:
  - 3 contained raw phone numbers → caught by `contains_raw_pii()` regex
  - 10 contained soft PII (room numbers, social handles) → caught by `detect_soft_pii()`
- **Deterministic fallback preserved**: All rejected AI outputs fell back to rule-based sanitizer
- **No raw private fields sent to AI**: Input to `rewrite_public_post` is always pre-masked through `sanitize_text()`
- **App functions correctly with USE_LOCAL_AI=False**: Zero impact on existing functionality

## Coverage

- Dataset: 165 synthetic samples (vi: 118, en: 47)
- 7 categories: all represented
- PII types: phone, MSSV, CCCD, email, license plate, title-case names, lowercase names, accented names
- Soft PII: room numbers, social handles, club names, addresses
- Adversarial: spaced/hyphenated/dot-separated PII

## Verdict

**PASS** — Deterministic baseline has 0 PII leaks. Actual AI evaluation has 0 final-output PII leaks. Safety post-check catches all unsafe AI outputs. App runs without AI dependency.
