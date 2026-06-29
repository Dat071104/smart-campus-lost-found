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

## Smoke Mode

Smoke mode is a **small-scale live-teacher validation path** that generates a
minimal synthetic dataset (default 5 records × 7 categories = 35 total) to
verify prompt–parser–validator end-to-end flow before committing to a full
490-record official run.

> **WARNING — smoke data is NOT for final training.**
> Every smoke manifest permanently records `usable_for_training=false`,
> `official_dataset=false`, and `split_frozen=false`. Never feed
> `smoke_dataset/` files into LLamaFactory or any training pipeline.

Smoke output is written exclusively to:

```
D:\LNF_external_runs\phase11d_a\smoke_dataset\
```

The official `dataset/` directory is **never touched** by smoke mode.
A hard guard raises `ValueError` if the smoke directory would resolve to
the official dataset directory.

### Smoke Command (5 records per category, 35 total)

```powershell
$env:DEEPSEEK_API_KEY='set-in-shell-only'
.\backend\.venv\Scripts\python -m app.training.phase11d_a.prepare_category_dataset --smoke-live-teacher
```

### Safer smoke retry (6 batches per bucket, more retry room)

```powershell
$env:DEEPSEEK_API_KEY='set-in-shell-only'
.\backend\.venv\Scripts\python -m app.training.phase11d_a.prepare_category_dataset --smoke-live-teacher --smoke-per-category 5 --batch-size 5 --max-batches-per-bucket 6
```

### Custom smoke quota

```powershell
$env:DEEPSEEK_API_KEY='set-in-shell-only'
.\backend\.venv\Scripts\python -m app.training.phase11d_a.prepare_category_dataset --smoke-live-teacher --smoke-per-category 3
```

### Smoke output files

- `category_synth_smoke.json`
- `smoke_manifest.json`
- `pii_scan_report.json`
- `smoke_split_report.md`

### Mutual exclusions

`--smoke-live-teacher` cannot be combined with `--dry-run` or `--live-teacher`.
The `--target-per-category` guard still rejects any value other than `70` even
in smoke mode.
