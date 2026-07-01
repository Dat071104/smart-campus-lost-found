# Phase 11D-C3 — External Runtime Injection Plan

**Phase**: 11D-C3  
**Status**: IMPLEMENTED  
**Date**: 2026-07-01  
**Safety wording (verbatim)**:

> The Qwen3-4B r8 adapter is a demo candidate for category suggestion behind
> deterministic parsing and fallback. It is not a strict-JSON-clean final model
> and is not a safety authority.

---

## Purpose

This document summarizes the external runtime injection plan and execution details for Phase 11D-C3 real
prompt-only evaluation. 

> [!WARNING]
> The external runtime is prompt-only and does not prove final runtime approval. The Qwen3-4B r8 adapter remains category-only evidence from Phase 11D-A and remains external. Phase 11D-C3 prompt-only assist evaluation is separate.

---

## 1. C3-1 Implementation Status

The external runtime interface is fully implemented:
1. **External HTTP Client**: Defined under `backend/app/evaluation/phase11d_c/external_client.py` as `ExternalHTTPAssistClient` / `OllamaHTTPAssistClient`.
2. **Evaluation Runner Support**: The `run_phase11d_c_eval` function in `runner.py` accepts the injected external client and returns proper metadata:
   - `phase = "11D-C3"`
   - `mock_only = False`
   - `real_model_evaluated = True` (upon success)
   - `runtime_name` and `model_name` fields are recorded.
3. **CLI Arguments & Restrictions**: `run_eval.py` accepts `--mode external`, `--endpoint`, and `--model` while strictly refusing any `--model-path` or `--adapter-path`.
4. **PII and Redaction Policy**:
   - Prompts are never dumped to report artifacts.
   - Raw model outputs are scanned for PII. If PII is found, it is replaced with `[REDACTED — raw PII detected in model output]`.
   - Failure case outputs are truncated to 500 characters max.

---

## 2. How to Run Evaluations

### Run Mock mode (default)
Runs offline, deterministic mock cases using the mock assistant model.
```powershell
.\.venv\Scripts\python -m app.evaluation.phase11d_c.run_eval
```

### Run Real External evaluation
Requires configuring the external endpoint and model name. 

#### Option A: Using CLI Arguments
```powershell
.\.venv\Scripts\python -m app.evaluation.phase11d_c.run_eval --mode external --endpoint http://localhost:11434 --model qwen3:4b-r8
```

#### Option B: Using Environment Variables
```powershell
$env:EXTERNAL_AI_ENDPOINT="http://localhost:11434"
$env:EXTERNAL_AI_MODEL="qwen3:4b-r8"
.\.venv\Scripts\python -m app.evaluation.phase11d_c.run_eval --mode external
```

### Options
- `--include-optional`: Includes optional tasks like `admin_report_summary`.
- `--limit-priority`: Limits evaluation run to only the three priority tasks (`suggest_title`, `rewrite_public_post`, `detect_soft_pii`).

---

## 3. Key Design Decisions & Boundary Enforcement

1. **No local model files inside repo**: The external client executes HTTP requests to the provided API and does not attempt to load any local weight files.
2. **Robust Timeout**: Timeout is set to 30.0 seconds per HTTP call. Urllib/network timeout exceptions are caught and raised as `RuntimeError` to prevent hanging.
3. **Strict Parameter Refusal**: CLI arguments containing `--model-path` or `--adapter-path` are explicitly caught and rejected before any parsing begins.
