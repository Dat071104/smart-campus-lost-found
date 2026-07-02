# AI Evaluation Limitations and Blocker Log

This document lists the limitations of Qwen3-4B r8 model performance, evaluation limits, and the manual review outcomes that blocked runtime promotion for title suggestion, public post rewrite, and soft-PII warning features.

---

## 1. Gateway and Parser Evaluation Limitations

### Strict JSON Output Failures
- **The Fact**: The Qwen3-4B r8 model failed strict JSON evaluation completely.
- **Metric**: **0.0% strict JSON accuracy** (49/49 invalid JSON count).
- **Why**: The model's template wrapper outputted trailing/leading tag markers (e.g., `</tool_call>`) outside the JSON block.
- **Limitation**: The raw model output is never safe to parse directly with standard JSON utilities. It always requires wrapper-stripping preprocessing.

### Recovered Accuracy is Diagnostic-Only
- **The Fact**: The recovered accuracy of **93.88%** (46/49 correct) is a diagnostic metric, not a strict JSON metric.
- **Why**: It represents performance *after* the deterministic parser strips known wrapper tags.
- **Limitation**: Claiming a "93.88% accuracy model" is misleading without clarifying that this accuracy is contingent upon the repo's custom parsing logic.
- **Weakest Class**: The weakest category is `vehicle_related` (71.43% accuracy), confused with `key` and `other`.

---

## 2. Prompt-Only (C3) Evaluation Limitations

### Automatic Pass is NOT Runtime Approval
- **The Fact**: The C3-4 prompt iteration passed the automatic evaluation gate for 15 synthetic cases. This is evidence of template correctness, not runtime approval.
- **Why**: C3-4 was run as an operator-controlled prompt-only test on clean, pre-masked mock inputs. It does not measure performance on live inputs or evaluate visual quality/adherence to translation keys.

---

## 3. Manual Review (D0.6) Blocker Log

Manual review of the outputs from the automatically-passed C3-4R run resulted in a **net blocked decision**, stopping runtime integration.

### Overall Scorecard
- **Pass**: 6 / 15
- **Needs Revision**: 8 / 15
- **Blocked (Critical Violation)**: 1 / 15
- **Result**: **FAIL (Deferred)**

### Key Failure Categories

#### 1. Vietnamese Locale Drift (High Severity)
- **The Problem**: Multiple cases targeting the Vietnamese locale (`vi`) returned English output (e.g., `suggest_title_vi_phone_03` returned `"Lost iPhone with green case"` instead of Vietnamese).
- **Impact**: Breaks multilingual user experience and violates requirements.

#### 2. Meaning Drift and Factual Hallucinations
- **The Problem**: Rewrite models added invented details or changed the lost/found direction.
  - `rewrite_public_post_vi_wallet_01`: Inverted lost/found meaning.
  - `rewrite_public_post_vi_key_03`: Invented a location ("Student Union Building A") and returned English instead of Vietnamese.

#### 3. Privacy Retention Blockers (Critical Severity)
- **The Problem**: Case `detect_soft_pii_en_private_social_04` had its accepted output echo the raw social handle (`campusfinder_12`) from the input prompt.
- **Impact**: Violates the privacy policy stating that AI outputs must not retain or echo private identifiers. The output was withheld from the evidence set to prevent PII commitment.

---

## 4. Operational and Test Limitations

- **No Production Reliability Claims**: No load tests, latency distribution profiles, or token-cost calculations were performed. Ollama execution is dependent on local GPU/CPU availability.
- **No Full E2E Database Claims**: Database-backed integration tests for draft creation routing were not run because PostgreSQL was unavailable during execution. Unit-level mock tests are the only current verification source.
