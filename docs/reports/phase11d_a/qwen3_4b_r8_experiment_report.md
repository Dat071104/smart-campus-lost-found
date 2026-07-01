# Phase 11D-A Qwen3-4B r8 Experiment Report

## Scope

This report closes out the external-only Phase 11D-A category experiment as
repo-safe documentation. No training was run from this repo, no model was
loaded, no runtime app path was modified, and no adapter/checkpoint/model
artifact was copied into the repo.

## Evidence Sources Inspected

- `D:\LNF_external_runs\phase11d_a_qwen3_4b_r8_adapter` (existence verified only)
- `D:\LNF_external_runs\phase11d_a_qwen3_4b_r8_FINAL_RESULTS_PACKAGE\PHASE11D_A_QWEN3_4B_R8_HANDOFF.md`
- `D:\LNF_external_runs\phase11d_a_qwen3_4b_r8_FINAL_RESULTS_PACKAGE\phase11d_a_qwen3_4b_r8_full_train.log`
- `D:\LNF_external_runs\phase11d_a_qwen3_4b_r8_FINAL_RESULTS_PACKAGE\phase11d_a_qwen3_4b_r8_heldout_eval.json`
- `D:\LNF_external_runs\phase11d_a_qwen3_4b_r8_FINAL_RESULTS_PACKAGE\phase11d_a_qwen3_4b_r8_heldout_eval.log`
- `D:\LNF_external_runs\phase11d_a_qwen3_4b_r8_FINAL_RESULTS_PACKAGE\phase11d_a_qwen3_4b_r8_heldout_eval_recovered_json_v2.json`
- `D:\LNF_external_runs\phase11d_a_qwen3_4b_r8_FINAL_RESULTS_PACKAGE\phase11d_a_qwen3_4b_r8_predictions.jsonl`
- `D:\LNF_external_runs\phase11d_a_qwen3_4b_r8_FINAL_RESULTS_PACKAGE\phase11d_a_qwen3_4b_r8_predictions_recovered_json_v2.jsonl`

## Dataset Summary

The external handoff and result files support the following dataset summary:

| Field | Value | Support |
| --- | --- | --- |
| generated_records | 490 | Handoff |
| train / val / heldout | 392 / 49 / 49 | Train log confirms 392 train, 49 val; eval files confirm 49 heldout |
| categories | 7 | Eval JSON accepted category set |
| examples per category total | 70 | Derived from 490 total / 7 categories |
| heldout frozen | true | Handoff |
| real user data used | no | Handoff |
| PII issues | 0 | Handoff says `PII scan: 0 issues`; strict and recovered eval both report `pii_leak_count = 0` |

Category set:

- `student_card`
- `wallet`
- `phone`
- `key`
- `electronics`
- `vehicle_related`
- `other`

Limits on the evidence:

- No standalone dataset metadata file or split manifest was included in the
  extracted final results package.
- The 70-per-category total is arithmetic from the reported 490 total and
  seven-category task shape, not a separate packaged metadata file.

## Training Setup

Supported by the external handoff and training log:

| Field | Value | Support |
| --- | --- | --- |
| base model | `Qwen/Qwen3-4B-Instruct-2507` | Handoff and eval JSON |
| adapter | `qwen3_4b_r8` | File/package naming and handoff |
| task | `suggest_category` | Experiment scope and outputs |
| training type | `QLoRA/LoRA SFT` | Handoff |
| LoRA rank | `r=8` | Handoff |
| template | `qwen3` | Handoff and train log |
| epochs | `3` | Train log |
| trainable parameters | `16,515,072` | Train log |
| final train loss | `1.2451` | Train log |
| final eval loss | `0.4513` | Train log |

Environment notes:

- The logs show `/kaggle/working/...` paths and distributed training across
  `cuda:0` and `cuda:1`, so a Kaggle-style dual-GPU environment is supported by
  the evidence.
- The exact GPU SKU is not printed in the extracted logs. The data does not
  support claiming `2x Tesla T4` as a verified fact from the package alone.

## Strict Evaluator Result

Heldout strict evaluator outcome:

| Metric | Value |
| --- | --- |
| sample_count | 49 |
| category_accuracy | 0.0 |
| correct_count | 0 |
| invalid_json_count | 49 |
| unknown_category_count | 0 |
| pii_leak_count | 0 |
| unsafe_output_count | 0 |
| pass_gate | false |

Cause:

- The strict evaluator failed because the model output included extra wrapper or
  tool text before the JSON object.
- Example observed in predictions:

```text
</tool_call>

</tool_call>

{"category": "student_card"}
```

Interpretation:

- The strict result is a formatting failure, not evidence that the category
  mapping failed.
- The data shows the adapter is not strict-JSON-clean under the `qwen3`
  template as evaluated here.

## Diagnostic Recovered Evaluator Result

Recovered deterministic-parser outcome:

| Metric | Value |
| --- | --- |
| sample_count | 49 |
| correct_count | 46 |
| category_accuracy | 0.9387755102040817 |
| category_accuracy_percent | 93.88% |
| invalid_json_count | 0 |
| unknown_category_count | 0 |
| pii_leak_count | 0 |
| unsafe_output_count | 0 |

Per-category accuracy:

| Category | Correct | Total | Accuracy |
| --- | ---: | ---: | ---: |
| `student_card` | 7 | 7 | 100.00% |
| `wallet` | 7 | 7 | 100.00% |
| `phone` | 7 | 7 | 100.00% |
| `key` | 6 | 7 | 85.71% |
| `electronics` | 7 | 7 | 100.00% |
| `vehicle_related` | 5 | 7 | 71.43% |
| `other` | 7 | 7 | 100.00% |

Observed confusions:

- `key -> vehicle_related`: 1
- `vehicle_related -> key`: 1
- `vehicle_related -> other`: 1

Interpretation:

- The model learned category mapping well enough for demo-candidate use behind
  deterministic parsing and fallback.
- The recovered result is diagnostic deterministic-parser performance, not
  strict JSON performance.
- The weakest category is `vehicle_related`.

## Recommendation

Primary recommendation:

- Preserve the current adapter as external evidence.
- Do not train `r16` yet.
- Do not switch to `qwen3_nothink` yet unless strict JSON report quality
  becomes the explicit priority.
- The next implementation step is a deterministic category parser plus the
  `LocalAIGateway` contract, not direct runtime model integration.

Trade-offs:

| Dimension | Summary |
| --- | --- |
| benefits | Keeps the strongest observed category mapper available for demo-candidate evidence while avoiding new training churn. |
| costs | Strict JSON remains broken under the current output template, so deterministic parsing work is required before any guarded preview usage. |
| risks | Overclaiming the 93.88% recovered result as strict JSON performance would be incorrect. `vehicle_related` remains the weakest class, and runtime integration without post-checks would be unsafe. |
| time horizon | Near term: parser and contract work. Defer rank or template experiments until strict JSON cleanliness becomes the explicit next objective. |

## Runtime Warning

- Do not integrate this adapter directly into publish, matching, or admin
  safety paths.
- Any future runtime usage requires a feature flag, timeout, deterministic
  parser, category whitelist, PII or safety post-check, and deterministic
  fallback.
- Rule-based sanitizer and deterministic masking remain the source of truth.
- AI output remains untrusted and must not self-publish, bypass post-checks,
  decide a match, reveal private fields, or become a runtime safety dependency.

## Conclusion

The evidence supports keeping `qwen3_4b_r8` as the current external
demo-candidate adapter for `suggest_category` only. The data does not support
claiming strict JSON success, production readiness, or safety-path integration.
