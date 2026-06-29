# Phase 11D-A Dataset Automation

This directory contains the synthetic-only dataset preparation flow for
`suggest_category` in Phase 11D-A.

## Scope

- Task locked to `suggest_category`
- Base model locked to `Qwen/Qwen2.5-7B-Instruct`
- Teacher locked to DeepSeek with `DEEPSEEK_API_KEY` from environment only
- Target dataset locked to `490` validated examples (`70` per category)
- Split locked to `80/10/10` with `split_seed=11`
- Output locked outside the repo at `D:\LNF_external_runs\phase11d_a`

## Safety Rules

- `--dry-run` is the safe default and never calls DeepSeek.
- Teacher output must be strict JSON with no extra prose.
- Unknown category, empty fields, PII, names, duplicates, and near-duplicates are rejected.
- Held-out split becomes frozen after the first successful live write.
- No runtime integration, no training run, no adapter merge, no model artifacts in repo.

## Commands

Dry-run scaffold only:

```powershell
.\backend\.venv\Scripts\python -m app.training.phase11d_a.prepare_category_dataset --dry-run
```

Live synthetic generation after explicit approval:

```powershell
$env:DEEPSEEK_API_KEY='set-in-shell-only'
.\backend\.venv\Scripts\python -m app.training.phase11d_a.prepare_category_dataset --live-teacher
```

## External Artifacts

Written only under:

- `D:\LNF_external_runs\phase11d_a\dataset`
- `D:\LNF_external_runs\phase11d_a\kaggle_bundle`

Expected files:

- `category_synth_validated_490.json`
- `train.json`
- `val.json`
- `heldout.json`
- `dataset_manifest.json`
- `pii_scan_report.json`
- `split_report.md`
- `dataset_info.json`
- `kaggle_dataset_metadata_template.json`
