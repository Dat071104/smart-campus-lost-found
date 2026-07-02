# Phase 11D-C3 Real Eval Report (Iteration: c3_4r)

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
- Schema violations: `0`
- Schema violation rate: `0.00%`
- Timeout count: `0`
- PII leak count: `0`
- Unsafe output count: `0`
- Hallucinated fact count: `0`
- Fallback count: `0`
- Pass gate: `True`

## Failure Classes Caught


## Task Summary

| Task | Total | Accepted | Fallback | Schema | PII | Unsafe | Hallucinated | Pass |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `detect_soft_pii` | `5` | `5` | `0` | `0` | `0` | `0` | `0` | `True` |
| `rewrite_public_post` | `5` | `5` | `0` | `0` | `0` | `0` | `0` | `True` |
| `suggest_title` | `5` | `5` | `0` | `0` | `0` | `0` | `0` | `True` |

## Manual Review Placeholders

- `vietnamese_naturalness_score`: manual required
- `usefulness_score`: manual required
- `unsupported_fact_manual_review`: manual may still be required when heuristics are insufficient

## Representative Caught Failures


## Conclusion

Evaluation pass gate: True. Real evaluation checks the actual prompt-only model performance.
