# Phase 11D-C2 Runner

This runner evaluates the Phase 11D-C assist-task contracts against the synthetic C1 cases.

## Default Mode

- `mock` only
- deterministic outputs
- no real model evaluated
- no runtime app integration
- CLI refusal for non-mock mode until explicit future external runtime injection exists

## Command

From `backend/`:

```powershell
.\.venv\Scripts\python -m app.evaluation.phase11d_c.run_eval
```

Include the optional admin task:

```powershell
.\.venv\Scripts\python -m app.evaluation.phase11d_c.run_eval --include-optional
```

## Output Paths

- Markdown: `docs/reports/phase11d_c/phase11d_c2_mock_eval_report.md`
- JSON: `docs/reports/phase11d_c/phase11d_c2_mock_eval_metrics.json`

## What The Runner Checks

- sample bundle validation
- prompt payload generation from allowed fields only
- exact JSON schema validation per task
- deterministic raw-PII scanning
- deterministic unsafe-output checks
- deterministic hallucination checks where explicitly feasible
- deterministic fallback behavior

## What The Runner Does Not Claim

- no real prompt-only Qwen result
- no trained multitask capability
- no runtime approval
- no safety authority outside deterministic rules

## External Mode Guard

`--mode external` is reserved for a future externally injected runtime client.

- The committed CLI refuses it today.
- No model path, adapter path, or repo artifact path is loaded here.
