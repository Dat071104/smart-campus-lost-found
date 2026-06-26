# Phase 11C QLoRA Preparation

This directory prepares the QLoRA fine-tuning workstream for `Qwen2.5:7b` without running real training in-repo.

## Scope

- Primary path: LLaMA-Factory + QLoRA
- Backup path: Hugging Face TRL `SFTTrainer`
- Teacher candidate: DeepSeek V4 Pro via env-only configuration
- Runtime target: Kaggle first, Colab backup
- Dataset policy: synthetic only, no real user data, no eval leakage

## Safety Rules

- `app.services.sanitizer.sanitize_text` remains the source of truth.
- Teacher outputs are untrusted until validated.
- Any teacher output containing raw PII or copied full names must be rejected.
- Held-out eval data must never be used for training.
- Output directories must stay outside the git repo.
- Do not commit adapters, checkpoints, datasets with real data, or API keys.

## Files

- `schemas.py`: stable JSONL schema and validation helpers
- `teacher_client.py`: DeepSeek teacher scaffold with strict JSON validation
- `generate_teacher_dataset.py`: staged synthetic patch generation scaffold
- `validate_training_data.py`: JSONL validation and safety checks
- `split_train_eval.py`: deterministic grouped split with simple dedup
- `configs/`: LLaMA-Factory and TRL template configs
- `notebooks/`: Kaggle and Colab notebook templates

## Patch Plan

- Patch A: `rewrite_public_post`, start with 300-500 examples
- Patch B: `suggest_category`, start with 300-500 examples
- Patch C: `detect_soft_pii`, start with 300-500 examples
- Patch D: multitask adapter only after A/B/C results are compared

Supported size presets: `300`, `500`, `1000`, `1500`, `3000`

## Example Commands

Validate a JSONL file:

```powershell
.\backend.venv\Scripts\python -m app.training.phase11c.validate_training_data `
  --input D:\safe-data\phase11c\rewrite_patch_a.jsonl
```

Create a deterministic split:

```powershell
.\backend.venv\Scripts\python -m app.training.phase11c.split_train_eval `
  --input D:\safe-data\phase11c\rewrite_patch_a.jsonl `
  --output-dir D:\safe-data\phase11c\splits
```

Preview teacher generation settings without making API calls:

```powershell
.\backend.venv\Scripts\python -m app.training.phase11c.generate_teacher_dataset `
  --patch A --count 300
```

## Notes

- The scripts are scaffolds for external GPU environments.
- The templates intentionally avoid machine-specific paths.
- No training is started by default anywhere in this directory.
