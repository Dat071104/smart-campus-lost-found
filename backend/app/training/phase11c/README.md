# Phase 11C QLoRA Preparation

This directory prepares the QLoRA fine-tuning workstream for `Qwen2.5:7b`
without running real training in-repo.

## Scope

- Primary path: LLaMA-Factory + QLoRA
- Backup path: Hugging Face TRL `SFTTrainer`
- Teacher candidate: DeepSeek V4 Pro via env-only configuration
- Runtime target: Kaggle first, Colab backup
- Dataset policy: synthetic only, no real user data, no eval leakage

## Safety Rules

- `app.services.sanitizer.sanitize_text` remains the source of truth.
- Deterministic sanitizer + post-check remain mandatory after any model output.
- Teacher outputs are untrusted until validated.
- Any teacher output containing raw PII or copied full names must be rejected.
- Held-out eval data must never be used for training.
- Output directories must stay outside the git repo.
- Do not commit adapters, checkpoints, datasets with real data, or API keys.
- Do not deploy any adapter to the app runtime from Phase 11D-A.

## Approved Operator Path

- First approved experiment: `Phase 11D-A - category-only QLoRA small-patch`.
- First task: `suggest_category`.
- Runtime: external GPU only (Kaggle first, Colab backup, or equivalent external environment).
- Held-out eval must stay fixed and isolated from train/validation.
- Category patch is first; `rewrite_public_post`, `detect_soft_pii`, and multitask adapters are not first.
- No production deployment, no runtime integration, and no model/adapters/checkpoints committed to the repo.
- The current helper CLI still keeps legacy preset IDs from Phase 11C scaffolding; use the category task/preset even if the preset letter is not `A`.

## Files

- `schemas.py`: stable JSONL schema and validation helpers
- `teacher_client.py`: DeepSeek teacher scaffold with strict JSON validation
- `generate_teacher_dataset.py`: staged synthetic patch generation scaffold
- `validate_training_data.py`: JSONL validation and safety checks
- `split_train_eval.py`: deterministic grouped split with simple dedup
- `configs/`: LLaMA-Factory and TRL template configs
- `notebooks/`: Kaggle and Colab notebook templates

## Experiment Order

- First approved run: Phase 11D-A category patch for `suggest_category`, start with 300-500 examples.
- `rewrite_public_post` only after a fresh gate beyond Phase 11D-A.
- `detect_soft_pii` only after a fresh gate beyond Phase 11D-A.
- Multitask adapter only after single-task results are compared and a new gate is approved.

## Legacy Preset Map In Current Scaffold

- Preset `A`: `rewrite_public_post`
- Preset `B`: `suggest_category`
- Preset `C`: `detect_soft_pii`
- Preset `D`: multitask adapter gate

Supported size presets: `300`, `500`, `1000`, `1500`, `3000`

## Example Commands

Validate a JSONL file:

```powershell
.\backend.venv\Scripts\python -m app.training.phase11c.validate_training_data `
  --input D:\safe-data\phase11c\category_patch_a.jsonl
```

Create a deterministic split:

```powershell
.\backend.venv\Scripts\python -m app.training.phase11c.split_train_eval `
  --input D:\safe-data\phase11c\category_patch_a.jsonl `
  --output-dir D:\safe-data\phase11c\splits
```

Preview teacher generation settings without making API calls:

```powershell
.\backend.venv\Scripts\python -m app.training.phase11c.generate_teacher_dataset `
  --patch B --count 300
```

## Notes

- The scripts are scaffolds for external GPU environments.
- The templates intentionally avoid machine-specific paths.
- No training is started by default anywhere in this directory.
- Some external notebook templates may still use generic placeholder dataset names or legacy preset letters; for Phase 11D-A, switch them to the category-first dataset/task before any external run.
