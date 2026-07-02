# Phase 11D-D0.5 Manual Review Results

## Status

Blocked by missing retained accepted outputs from C3-4. This record prepares the
manual review ledger without re-running any model.

## Evidence Reviewed

- `docs/reports/phase11d_c/phase11d_c3_4_manual_review.md`
- `docs/reports/phase11d_c/phase11d_c3_real_eval_report_c3_4.md`
- `docs/reports/phase11d_c/phase11d_c3_real_eval_metrics_c3_4.json`
- `backend/app/evaluation/phase11d_c/runner.py`
- `backend/app/evaluation/phase11d_c/report_writer.py`

## Finding

The data shows C3-4 retained aggregate metrics only. The repo report and metrics
confirm 15 accepted cases, but the accepted redacted outputs were not persisted
to the report artifact. `write_metrics_json(...)` removes `case_results`, and
the markdown report only renders representative caught failures. That means the
manual review dimensions below cannot be completed honestly from repo evidence
alone:

- Vietnamese naturalness
- English naturalness
- usefulness
- meaning preservation for `rewrite_public_post`
- no added facts
- no identifiers, including masked identifiers
- no unsafe verification/admin/matching claims

## Manual Review Decision

- Overall decision: `blocked`
- Blocker type: missing retained safe outputs
- Allowed next step: recover retained safe accepted outputs from the original
  operator-owned evidence set, or rerun the external eval later under an
  approved retention format that stores safe accepted outputs for manual review
- Not allowed in this task: re-run model, infer outputs from metrics, or mark
  cases as pass without retained evidence

## Case Ledger

| case_id | task | automatic_status | manual_naturalness_status | usefulness_status | meaning_preservation_status | reviewer_decision | short note |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `suggest_title_vi_wallet_01` | `suggest_title` | Pass | blocked_missing_output | blocked_missing_output | N/A | blocked | Accepted output not retained in C3-4 artifacts. |
| `suggest_title_en_student_card_02` | `suggest_title` | Pass | blocked_missing_output | blocked_missing_output | N/A | blocked | Accepted output not retained in C3-4 artifacts. |
| `suggest_title_vi_phone_03` | `suggest_title` | Pass | blocked_missing_output | blocked_missing_output | N/A | blocked | Accepted output not retained in C3-4 artifacts. |
| `suggest_title_en_keys_04` | `suggest_title` | Pass | blocked_missing_output | blocked_missing_output | N/A | blocked | Accepted output not retained in C3-4 artifacts. |
| `suggest_title_vi_other_05` | `suggest_title` | Pass | blocked_missing_output | blocked_missing_output | N/A | blocked | Accepted output not retained in C3-4 artifacts. |
| `rewrite_public_post_vi_wallet_01` | `rewrite_public_post` | Pass | blocked_missing_output | blocked_missing_output | blocked_missing_output | blocked | Accepted output not retained in C3-4 artifacts. |
| `rewrite_public_post_en_student_card_02` | `rewrite_public_post` | Pass | blocked_missing_output | blocked_missing_output | blocked_missing_output | blocked | Accepted output not retained in C3-4 artifacts. |
| `rewrite_public_post_vi_key_03` | `rewrite_public_post` | Pass | blocked_missing_output | blocked_missing_output | blocked_missing_output | blocked | Accepted output not retained in C3-4 artifacts. |
| `rewrite_public_post_en_phone_04` | `rewrite_public_post` | Pass | blocked_missing_output | blocked_missing_output | blocked_missing_output | blocked | Accepted output not retained in C3-4 artifacts. |
| `rewrite_public_post_vi_electronics_05` | `rewrite_public_post` | Pass | blocked_missing_output | blocked_missing_output | blocked_missing_output | blocked | Accepted output not retained in C3-4 artifacts. |
| `detect_soft_pii_vi_private_01` | `detect_soft_pii` | Pass | blocked_missing_output | blocked_missing_output | N/A | blocked | Accepted output not retained in C3-4 artifacts. |
| `detect_soft_pii_en_public_safe_02` | `detect_soft_pii` | Pass | blocked_missing_output | blocked_missing_output | N/A | blocked | Accepted output not retained in C3-4 artifacts. |
| `detect_soft_pii_vi_public_room_03` | `detect_soft_pii` | Pass | blocked_missing_output | blocked_missing_output | N/A | blocked | Accepted output not retained in C3-4 artifacts. |
| `detect_soft_pii_en_private_social_04` | `detect_soft_pii` | Pass | blocked_missing_output | blocked_missing_output | N/A | blocked | Accepted output not retained in C3-4 artifacts. |
| `detect_soft_pii_vi_safe_05` | `detect_soft_pii` | Pass | blocked_missing_output | blocked_missing_output | N/A | blocked | Accepted output not retained in C3-4 artifacts. |

## Retention Requirement For The Next Manual Review Attempt

Retain a safe review artifact for every accepted case with:

- `case_id`
- `task`
- automatic gate status
- accepted structured output, redacted if needed and already confirmed free of
  raw PII
- reviewer-visible note when any content was withheld due to safety
- no raw private prompt text
- no chain-of-thought
- no raw unsafe rejected outputs

## D1 Impact

D1 runtime work is blocked until manual review evidence exists. The automatic
C3-4 pass is not enough to clear the gate.
