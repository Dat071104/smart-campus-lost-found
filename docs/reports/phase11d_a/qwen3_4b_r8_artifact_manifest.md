# Phase 11D-A Qwen3-4B r8 Artifact Manifest

## Status

This manifest records the external experiment artifacts that were inspected for
documentation only. Adapter, checkpoint, cache, and model artifacts remain
external and are not copied into or tracked by this repo.

## External Path Verification

- `D:\LNF_external_runs\phase11d_a_qwen3_4b_r8_adapter`: exists, directory
- `D:\LNF_external_runs\phase11d_a_qwen3_4b_r8_FINAL_RESULTS_PACKAGE`: exists, directory

## Discovered Files

| File | Size (bytes) | Size (MiB) | Notes |
| --- | ---: | ---: | --- |
| `phase11d_a_qwen3_4b_r8_adapter.zip` | 248602514 | 237.086 | External adapter archive; not copied into repo |
| `phase11d_a_qwen3_4b_r8_full_train.log` | 271991 | 0.259 | Training log |
| `PHASE11D_A_QWEN3_4B_R8_HANDOFF.md` | 2605 | 0.002 | External experiment handoff |
| `phase11d_a_qwen3_4b_r8_heldout_eval.json` | 2946 | 0.003 | Strict heldout eval metrics |
| `phase11d_a_qwen3_4b_r8_heldout_eval.log` | 118178 | 0.113 | Strict heldout eval log |
| `phase11d_a_qwen3_4b_r8_heldout_eval_recovered_json_v2.json` | 3168 | 0.003 | Recovered diagnostic eval metrics |
| `phase11d_a_qwen3_4b_r8_predictions.jsonl` | 15880 | 0.015 | Strict prediction records |
| `phase11d_a_qwen3_4b_r8_predictions_recovered_json_v2.jsonl` | 24116 | 0.023 | Recovered diagnostic prediction records |

## Expected File Check

| Expected artifact | Status | File |
| --- | --- | --- |
| heldout eval JSON | found | `phase11d_a_qwen3_4b_r8_heldout_eval.json` |
| predictions JSONL | found | `phase11d_a_qwen3_4b_r8_predictions.jsonl` |
| recovered eval JSON | found | `phase11d_a_qwen3_4b_r8_heldout_eval_recovered_json_v2.json` |
| recovered predictions JSONL | found | `phase11d_a_qwen3_4b_r8_predictions_recovered_json_v2.jsonl` |
| training log | found | `phase11d_a_qwen3_4b_r8_full_train.log` |
| heldout eval log | found | `phase11d_a_qwen3_4b_r8_heldout_eval.log` |
| dataset or split metadata file | not found as a separate packaged file | split facts came from handoff plus train/eval logs |

## Artifact Guard

Command used before and after documentation work:

```powershell
git ls-files | Select-String -Pattern '(gguf|safetensors|adapter|checkpoint|lora|qlora|\.bin|\.pt|\.pth|ollama|cache|\.arrow|\.parquet)$'
```

Pre-write result:

- No tracked repo files matched the forbidden artifact pattern.

Post-write result:

- No tracked repo files matched the forbidden artifact pattern.
