# Phase 11D-A - Category QLoRA Metric Report (Scaffold)

**Phase:** 11D-A
**Task:** `suggest_category` only
**Status:** SCAFFOLD - fill in after external GPU execution
**Date created:** 2026-06-29
**Base model:** `Qwen/Qwen2.5-7B-Instruct`
**Teacher model:** `deepseek-v4-pro` (synthetic data only)

---

## Dataset Summary

| Split | Size | Seed | Notes |
|---|---|---|---|
| Train | 392 | 11 | 80% of the official 490-record synthetic dataset |
| Validation | 49 | 11 | 10% of the official 490-record synthetic dataset |
| Held-out eval | 49 | 11 | 10% - never used for training |
| **Total** | **490** | 11 | Official validated synthetic dataset target |

Generation / validation / split artifact checks:

| Field | Value |
|---|---|
| Synthetic generator mode | `live` after full teacher run or curated manual top-up completion |
| DeepSeek teacher approved before live call | Required for the initial live generation only |
| Prompt version | `phase11d_a_category_teacher_v1` |
| Validated dataset file | `D:\LNF_external_runs\phase11d_a\dataset\category_synth_validated_490.json` |
| PII scan report | `D:\LNF_external_runs\phase11d_a\dataset\pii_scan_report.json` |
| Split report | `D:\LNF_external_runs\phase11d_a\dataset\split_report.md` |
| Held-out split frozen after official completion | `true` |
| Kaggle bundle metadata template prepared | `true` |

Category distribution:

| Category | Train | Validation | Held-out |
|---|---|---|---|
| `student_card` | 56 | 7 | 7 |
| `wallet` | 56 | 7 | 7 |
| `phone` | 56 | 7 | 7 |
| `key` | 56 | 7 | 7 |
| `electronics` | 56 | 7 | 7 |
| `vehicle_related` | 56 | 7 | 7 |
| `other` | 56 | 7 | 7 |

---

## Baseline (Phase 11B - before any QLoRA)

| Metric | Value | Source |
|---|---|---|
| Category accuracy | 77.58% | Phase 11B evaluation report |
| Final PII leaks | 0 | Phase 11B evaluation report |
| Unsafe outputs | 34 / 165 synthetic | Phase 11B evaluation report |
| Fallback count | 165 / 165 (AI disabled) | Phase 11B evaluation report |

---

## Rank Sweep Results (to fill after external GPU runs)

### r=8 (lora_rank=8, lora_alpha=16, lr=2e-4)

| Metric | Value |
|---|---|
| Category accuracy on held-out | - |
| Final PII leaks | - |
| Unsafe outputs | - |
| Validation loss (final epoch) | - |
| Training time (seconds) | - |
| GPU type | - |
| Adapter committed to repo | false |
| Pass gate (>= 85% cat acc, 0 PII) | - |

### r=16 (lora_rank=16, lora_alpha=32, lr=2e-4)

| Metric | Value |
|---|---|
| Category accuracy on held-out | - |
| Final PII leaks | - |
| Unsafe outputs | - |
| Validation loss (final epoch) | - |
| Training time (seconds) | - |
| GPU type | - |
| Adapter committed to repo | false |
| Pass gate (>= 85% cat acc, 0 PII) | - |

### r=32 (lora_rank=32, lora_alpha=64, lr=1e-4)

| Metric | Value |
|---|---|
| Category accuracy on held-out | - |
| Final PII leaks | - |
| Unsafe outputs | - |
| Validation loss (final epoch) | - |
| Training time (seconds) | - |
| GPU type | - |
| Adapter committed to repo | false |
| Pass gate (>= 85% cat acc, 0 PII) | - |

---

## Summary Comparison Table (to fill after all runs)

| Variant | Cat Acc (%) | PII Leaks | Unsafe Count | Passes Gate |
|---|---|---|---|---|
| Baseline (no adapter) | 77.58% | 0 | 34/165 | N/A |
| QLoRA r=8 | - | - | - | - |
| QLoRA r=16 | - | - | - | - |
| QLoRA r=32 | - | - | - | - |

**Pass gate:** Category accuracy >= 85.00%, final PII leaks = 0, unsafe count no worse than baseline.

---

## Acceptance Decision (to fill after all runs)

- [ ] Best rank variant identified: _TBD_
- [ ] Category accuracy >= 85.00% on held-out: _TBD_
- [ ] Final PII leaks = 0: _TBD_
- [ ] Unsafe/fallback rate no worse than baseline: _TBD_
- [ ] Adapter committed to repo: **NO** (invariant)
- [ ] Runtime integration: **NO** (invariant - Phase 11D-A is external experiment only)

---

## Stop Conditions Triggered

_None triggered as of scaffold creation. To be updated after external runs._

---

## Environment Record (to fill after execution)

| Field | Value |
|---|---|
| GPU type | - |
| VRAM | - |
| Runtime platform | Kaggle / Colab / other |
| LLaMA-Factory version | - |
| Transformers version | - |
| bitsandbytes version | - |
| PEFT version | - |
| Python version | - |
| CUDA version | - |

---

## Artifact Guard Confirmation

All entries below must remain `false` at all times for this phase:

| Check | Value |
|---|---|
| Adapter in `git ls-files` | false |
| Checkpoint in `git ls-files` | false |
| `.safetensors` in `git ls-files` | false |
| `.bin` / `.pt` / `.pth` in `git ls-files` | false |
| `.gguf` in `git ls-files` | false |
| `.arrow` / `.parquet` in `git ls-files` | false |

Run artifact guard before any commit:
```powershell
git ls-files | Select-String -Pattern '(gguf|safetensors|adapter|checkpoint|lora|qlora|\.bin|\.pt|\.pth|ollama|cache|\.arrow|\.parquet)$'
```
Expected output: (empty)
