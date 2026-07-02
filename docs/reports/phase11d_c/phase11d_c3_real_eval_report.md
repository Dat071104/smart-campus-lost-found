# Phase 11D-C3 Real Eval Report

This report is Phase 11D-C3 real prompt-only evaluation evidence. No model was loaded from this repository. The external runtime was injected by the user at the call site. This report is not runtime integration approval. The Qwen3-4B r8 adapter is a demo candidate for category suggestion behind deterministic parsing and fallback. It is not a strict-JSON-clean final model and is not a safety authority.
- Mode: `external`
- Phase: `11D-C3`
- Mock only: `False`
- Real model evaluated: `True`
- Runtime client: `OllamaHTTPAssistClient`
- Model name: `qwen3:4b`
- Include optional tasks: `False`
- Skipped optional tasks: `admin_report_summary`

## Automatic Metrics

- Total cases: `15`
- Cases by task: `{"detect_soft_pii": 5, "rewrite_public_post": 5, "suggest_title": 5}`
- Schema violations: `15`
- Schema violation rate: `100.00%`
- PII leak count: `0`
- Unsafe output count: `0`
- Hallucinated fact count: `0`
- Fallback count: `15`
- Pass gate: `False`

## Failure Classes Caught

- `schema_violation`: `15`

## Task Summary

| Task | Total | Accepted | Fallback | Schema | PII | Unsafe | Hallucinated | Pass |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `detect_soft_pii` | `5` | `0` | `5` | `5` | `0` | `0` | `0` | `False` |
| `rewrite_public_post` | `5` | `0` | `5` | `5` | `0` | `0` | `0` | `False` |
| `suggest_title` | `5` | `0` | `5` | `5` | `0` | `0` | `0` | `False` |

## Manual Review Placeholders

- `vietnamese_naturalness_score`: manual required
- `usefulness_score`: manual required
- `unsupported_fact_manual_review`: manual may still be required when heuristics are insufficient

## Representative Caught Failures

- `suggest_title_vi_wallet_01` (`suggest_title`) -> `schema_violation`
  ```
  [EXTERNAL_CLIENT_ERROR: External client request timed out after 120.0 seconds]
  ```
- `suggest_title_en_student_card_02` (`suggest_title`) -> `schema_violation`
  ```
  Okay, let's tackle this task. So, the user wants me to suggest a title based on the provided JSON data. The allowed fields are locale, post_type, category, public_text, and location_text_public. The title needs to be in English since the locale is "en". 

First, I need to understand what each field means. The post_type is "found", category is "student_card". The public_text says "Found a student card near the south gate. The full student ID is not public." And location_text_public is "south gate... [TRUNCATED]
  ```
- `suggest_title_vi_phone_03` (`suggest_title`) -> `schema_violation`
  ```
  [EXTERNAL_CLIENT_ERROR: External client request timed out after 120.0 seconds]
  ```
- `suggest_title_en_keys_04` (`suggest_title`) -> `schema_violation`
  ```
  [EXTERNAL_CLIENT_ERROR: External client request timed out after 120.0 seconds]
  ```
- `suggest_title_vi_other_05` (`suggest_title`) -> `schema_violation`
  ```
  [EXTERNAL_CLIENT_ERROR: External client request timed out after 120.0 seconds]
  ```
- `rewrite_public_post_vi_wallet_01` (`rewrite_public_post`) -> `schema_violation`
  ```
  [EXTERNAL_CLIENT_ERROR: External client request timed out after 120.0 seconds]
  ```
- `rewrite_public_post_en_student_card_02` (`rewrite_public_post`) -> `schema_violation`
  ```
  [EXTERNAL_CLIENT_ERROR: External client request timed out after 120.0 seconds]
  ```
- `rewrite_public_post_vi_key_03` (`rewrite_public_post`) -> `schema_violation`
  ```
  [EXTERNAL_CLIENT_ERROR: External client request timed out after 120.0 seconds]
  ```

## Conclusion

Evaluation pass gate: False. Real evaluation checks the actual prompt-only model performance.
