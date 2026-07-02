# Phase 11D Final Summary: Evidence Package

This document consolidates the evidence, safety claims, and outcomes of all sub-phases under Phase 11D of the Campus Lost & Found workstream.

---

## 1. Governance Wording (Core Claim)

> [!IMPORTANT]
> **The submitted build runs safely without AI. Local demo mode provides category assistance behind deterministic parsing and fallback. Prompt-only title, rewrite, and soft-PII tasks were evaluated but not promoted to runtime because manual review found quality and retention blockers. Safety-critical behavior remains deterministic.**

---

## 2. Inclusions (What Phase 11D Includes)

Phase 11D consists of a series of evidence-gathering, auditing, containment, and demo mapping exercises:

1. **Phase 11D-A: Qwen3-4B r8 Category Evidence**
   - Verified QLoRA category experiment results.
   - Identified that strict JSON parsing of raw model outputs fails due to wrapper/tool formats, but diagnostic parser-recovery yields 93.88% category accuracy.
2. **Phase 11D-B: Parser, Gateway, and Category Adoption**
   - Implemented a strict deterministic parser (`category_output_parser.py`) to handle wrapper cleanup, PII detection, and category whitelist enforcement.
   - Built the `LocalAIGateway` client wrapper with bounded timeout and fallback logic.
   - Wired draft category suggestion into `_resolve_category_for_draft()` when the user selects the `other` category during draft creation.
3. **Phase 11D-C: Prompt-only Assist Evaluation Evidence**
   - Conducted prompt-only external evaluation iterations (C3-2 to C3-4) through the external runtime interface, with separate simulated-client tests for the eval harness.
   - Verified that structured templates and masked identifier prompts could pass the automatic evaluation gate for title suggestion, description rewrite, and soft-PII detection on synthetic inputs.
4. **Phase 11D-D0 / D0.5 / D0.6: Integration Planning, Drift Audit, and Manual Review Blocker**
   - Outlined safety boundaries for demo candidate integration.
   - Conducted a comprehensive code audit revealing that legacy sanitizer paths could run un-gated AI calls during preview and publish.
   - Performed an honest manual review of the automatic evaluation outputs, which failed to clear the promotion gate (6/15 passed, 8/15 needed revision, 1/15 blocked due to echoing raw social handles).
5. **Phase 11D-D1: Runtime Drift Containment**
   - Contained runtime drift by removing the optional AI rewrite/soft-PII branch in `sanitizer.py::build_public_preview()`.
   - Replaced it with a 100% deterministic path, ensuring preview and publish remain completely safe and independent of AI models.
6. **Phase 11D-D2: Minimal Mode 0 / Mode 1 Category Demo**
   - Mapped out the minimal demo surface showing how Mode 0 runs without AI and Mode 1 runs category suggestion safely behind deterministic fallback.
   - Updated the demo script for operator verification.

---

## 3. Exclusions (What Phase 11D Excludes)

The following features and artifacts are explicitly out of scope and excluded from this runtime build:

- **Runtime Title Suggestion**: Deferred; not runtime-approved.
- **Runtime Public Post Rewrite**: Deferred; not runtime-approved.
- **Runtime Soft-PII Detection**: Deferred; regex-based deterministic scanner remains the sole authority.
- **OCR / YOLO / Vision**: No computer vision or image redaction features are present.
- **AI Matching / Chat / Admin Authority**: All matching algorithms, internal chat rules, and moderation reports remain entirely rule-based and deterministic.
- **Model Artifacts in Repo**: No model weights, checkpoints, LoRA adapters, Ollama caches, or dataset parquet files are committed to this repository.

---

## 4. Retained Metrics Summary

Below is a summary of the validated metrics across the sub-phases:

| Metric Group | Metric | Value | Reference File |
| --- | --- | --- | --- |
| **Category Gateway** | Diagnostic Accuracy | 93.88% | [qwen3_4b_r8_experiment_report.md](file:///D:/Project%20cua%20Dat/Campus_Lost&Found/docs/reports/phase11d_a/qwen3_4b_r8_experiment_report.md) |
| **Category Gateway** | Strict JSON Accuracy | 0.00% | [qwen3_4b_r8_experiment_report.md](file:///D:/Project%20cua%20Dat/Campus_Lost&Found/docs/reports/phase11d_a/qwen3_4b_r8_experiment_report.md) |
| **Auto Eval (C3-4)** | Pass Gate | True (15/15) | [phase11d_c3_real_eval_report_c3_4r.md](file:///D:/Project%20cua%20Dat/Campus_Lost&Found/docs/reports/phase11d_c/phase11d_c3_real_eval_report_c3_4r.md) |
| **Manual Review (D0.6)** | Net Status | **Blocked** | [phase11d_d0_6_manual_review_completed.md](file:///D:/Project%20cua%20Dat/Campus_Lost&Found/docs/reports/phase11d_d/phase11d_d0_6_manual_review_completed.md) |
| **Manual Review (D0.6)** | Pass Count | 6 / 15 | [phase11d_d0_6_manual_review_completed.md](file:///D:/Project%20cua%20Dat/Campus_Lost&Found/docs/reports/phase11d_d/phase11d_d0_6_manual_review_completed.md) |
| **Manual Review (D0.6)** | Needs Revision | 8 / 15 | [phase11d_d0_6_manual_review_completed.md](file:///D:/Project%20cua%20Dat/Campus_Lost&Found/docs/reports/phase11d_d/phase11d_d0_6_manual_review_completed.md) |
| **Manual Review (D0.6)** | Blocked Count | 1 / 15 | [phase11d_d0_6_manual_review_completed.md](file:///D:/Project%20cua%20Dat/Campus_Lost&Found/docs/reports/phase11d_d/phase11d_d0_6_manual_review_completed.md) |
| **Unit Tests** | Passed Test Count | 138 / 138 | [PHASE11D_TEST_LOG_SUMMARY.md](file:///D:/Project%20cua%20Dat/Campus_Lost&Found/docs/reports/phase11d_d/PHASE11D_TEST_LOG_SUMMARY.md) |
| **Artifact Guards** | Forbidden Files | 0 | [PHASE11D_ARTIFACT_GUARD_PROOF.md](file:///D:/Project%20cua%20Dat/Campus_Lost&Found/docs/reports/phase11d_d/PHASE11D_ARTIFACT_GUARD_PROOF.md) |

---

## 5. Next Steps

With Phase 11D closed, the repository is ready to transition to **Phase 12 (Admin, Expiry, Testing, and Final Release/Demo Hardening)**.
This transition maintains Mode 0 (AI disabled) as the default production mode, while keeping the category suggestion feature available as an opt-in demo candidate.
