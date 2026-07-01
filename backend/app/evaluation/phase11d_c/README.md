# Phase 11D-C Evaluation Scaffold

This directory holds the Phase 11D-C1 scaffold for prompt-only AI assist task evaluation.

## Scope

- Schema and contract helpers only
- Synthetic sample cases only
- No model loading
- No runtime integration

## Files

- `task_contracts.py`: compact machine-readable task contract metadata
- `eval_schema.py`: sample-case schema loader and validator
- `evaluators.py`: deterministic parser, post-check, fallback, and metric helpers
- `mock_model.py`: deterministic mock outputs that intentionally trigger failures
- `runner.py`: prompt-payload builder and evaluation orchestrator
- `report_writer.py`: concise Markdown and JSON report generation
- `run_eval.py`: CLI entrypoint for the mock/offline runner
- `README_RUNNER.md`: usage and scope notes for the runner
- `sample_cases.json`: small synthetic dataset for future prompt-only evaluation
- `README_NO_MODEL_RUN.md`: explicit no-model-run guardrails for Phase 11D-C1

## Design Notes

- This scaffold extends the existing `backend/app/evaluation/` area instead of creating a new framework.
- The current Qwen3-4B r8 adapter remains category-only evidence.
- Assist-task results must be reported separately from `suggest_category`.
- The C2 runner defaults to mock/offline mode and does not load a real model.
