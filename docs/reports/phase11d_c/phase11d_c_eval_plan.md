# Phase 11D-C Eval Plan

## Purpose

Phase 11D-C is evaluation preparation, not runtime integration.

- The current Qwen3-4B r8 adapter remains category-only evidence.
- Prompt-only assist-task evaluation must be reported separately from category suggestion evidence.
- No model will be loaded in Phase 11D-C1.

## Candidate Tasks

Required first-wave eval tasks:

1. `suggest_title`
2. `rewrite_public_post`
3. `detect_soft_pii`
4. `explain_match_reason`
5. `suggest_safe_verification_question`

Optional eval-only task:

6. `admin_report_summary`

## Phase 11D-C1 Deliverables

- task contracts
- measurable rubric
- small evaluation scaffold under `backend/app/evaluation/phase11d_c/`
- synthetic sample cases only
- no runtime wiring

## Evaluation Principles

- Synthetic data only. No real user data.
- VI and EN coverage where relevant.
- Deterministic parser and post-check remain mandatory for accepted outputs.
- Fallback must be available for every task.
- AI assist output is advisory, never authoritative on privacy, publish, matching, permissions, or admin actions.

## Sample Strategy

- Keep the sample set intentionally small and repo-safe.
- Target at least 5 synthetic cases per required task.
- Include safe and unsafe expectations.
- Include PII-heavy rewrite and soft-PII cases using synthetic values only.
- Keep `admin_report_summary` optional and disabled by default for the first run, even if sample cases exist.

## Proposed C2 Execution Flow

Phase 11D-C2 may run a prompt-only evaluation next, but only as an offline or operator-controlled evaluation step.

1. Load synthetic cases from `backend/app/evaluation/phase11d_c/sample_cases.json`.
2. For each case, send only the contract-approved input fields to the prompt boundary being evaluated.
3. Parse the response with the task schema and deterministic post-check for that task.
4. Reject any output that fails schema or safety checks.
5. Run deterministic fallback for rejected outputs and record the fallback reason.
6. Score human-review metrics for usefulness and VI naturalness where applicable.
7. Produce a separate eval report for each task or clearly partitioned multi-task report.

## What C2 Must Not Do

- no training
- no adapter changes
- no `qwen3_nothink` experiment
- no `r16` experiment
- no runtime app integration
- no publish-flow changes
- no sanitizer weakening
- no match, chat, or admin workflow integration
- no OCR, YOLO, or image-redaction scope

## Output Artifacts Expected From C2

- prompt template or prompt version identifier
- sample count per task
- metric totals and rates
- fallback counts and reasons
- pass/fail recommendation for evaluation only
- explicit note that runtime approval remains separate

## Stop Conditions

Stop the evaluation and mark the task as not approved if any of the following occurs:

- raw PII leak
- accepted unsafe output
- schema violation rate above gate
- unsupported new facts in rewrite or explanation tasks
- inability to enforce deterministic fallback

## Recommendation

Proceed to Phase 11D-C2 prompt-only evaluation next after this scaffold lands.

Reasoning:

- The repo now has category-only evidence and a deterministic parser pattern to reuse.
- The next missing piece is task-specific prompt-only evidence, not more runtime code.
- Running C2 without this contract layer would make results vague and easy to overclaim.
