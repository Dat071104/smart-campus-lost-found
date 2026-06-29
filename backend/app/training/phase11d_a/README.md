# Phase 11D-A Dataset Automation

This directory contains the synthetic-only dataset preparation flow for
`suggest_category` in Phase 11D-A.

## Scope

- Task locked to `suggest_category`
- Base model locked to `Qwen/Qwen2.5-7B-Instruct`
- Teacher locked to DeepSeek with `DEEPSEEK_API_KEY` from environment only
- Teacher model configurable via `--teacher-model` flag or `DEEPSEEK_TEACHER_MODEL` env var
  (default: `deepseek-v4-pro`; allowed: `deepseek-v4-pro`, `deepseek-v4-flash`)
- Target dataset locked to `490` validated examples (`70` per category)
- Split locked to `80/10/10` with `split_seed=11`
- Output locked outside the repo at `D:\LNF_external_runs\phase11d_a`

## Safety Rules

- `--dry-run` is the safe default and never calls DeepSeek.
- Teacher output must be strict JSON with no extra prose.
- Unknown category, empty fields, PII, names, duplicates, and near-duplicates are rejected.
- Held-out split becomes frozen after the first successful live write.
- No runtime integration, no training run, no adapter merge, no model artifacts in repo.
- API key is NEVER written to files, logs, manifests, or tests. Shell environment only.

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

## Configurable Teacher Model

Override teacher model via env (shell session only — never set in files or tests):

```powershell
$env:DEEPSEEK_TEACHER_MODEL='deepseek-v4-flash'
$env:DEEPSEEK_API_KEY='set-in-shell-only'
.\backend\.venv\Scripts\python -m app.training.phase11d_a.prepare_category_dataset --live-teacher
```

Or via CLI flag:

```powershell
$env:DEEPSEEK_API_KEY='set-in-shell-only'
.\backend\.venv\Scripts\python -m app.training.phase11d_a.prepare_category_dataset --live-teacher --teacher-model deepseek-v4-flash
```

Allowed values: `deepseek-v4-pro` (default), `deepseek-v4-flash`.
Any other value raises a `SystemExit` before any API call is made.

## Top-Up / Resume Mode

If a `--live-teacher` run wrote a `live_failure` manifest (e.g., 435/490 records collected),
use `--resume-live-failure` (alias `--top-up-live`) to generate only the missing records.

**Preconditions checked automatically:**
- Manifest must exist with `mode=live_failure`
- `split_frozen` must be `false`
- Existing dataset must be non-empty and validate cleanly

**Run top-up with default model (deepseek-v4-pro):**

```powershell
$env:DEEPSEEK_API_KEY='set-in-shell-only'
.\backend\.venv\Scripts\python -m app.training.phase11d_a.prepare_category_dataset --resume-live-failure
```

**Run top-up with deepseek-v4-flash (faster, lower cost):**

```powershell
$env:DEEPSEEK_TEACHER_MODEL='deepseek-v4-flash'
$env:DEEPSEEK_API_KEY='set-in-shell-only'
.\backend\.venv\Scripts\python -m app.training.phase11d_a.prepare_category_dataset --resume-live-failure
```

Or equivalently:

```powershell
$env:DEEPSEEK_API_KEY='set-in-shell-only'
.\backend\.venv\Scripts\python -m app.training.phase11d_a.prepare_category_dataset --resume-live-failure --teacher-model deepseek-v4-flash
```

**Verify manifest, split, and PII report after top-up:**

```powershell
# Check manifest: validation_passed and split_frozen must both be true
Get-Content D:\LNF_external_runs\phase11d_a\dataset\dataset_manifest.json | python -c "import sys,json; m=json.load(sys.stdin); print('OK' if m['validation_passed'] and m['split_frozen'] and m['generated_records']==490 else 'FAIL', m['generated_records'], m['validation_passed'], m['split_frozen'])"

# Check PII report: issues_found must be 0
Get-Content D:\LNF_external_runs\phase11d_a\dataset\pii_scan_report.json | python -c "import sys,json; r=json.load(sys.stdin); print('PII OK' if r['issues_found']==0 else 'PII FAIL', r['issues_found'])"

# Check dataset record count
Get-Content D:\LNF_external_runs\phase11d_a\dataset\category_synth_validated_490.json | python -c "import sys,json; d=json.load(sys.stdin); print(f'{len(d)} records')"

# Check split report
Get-Content D:\LNF_external_runs\phase11d_a\dataset\split_report.md
```

**If top-up still fails (target not met):**

The command exits `1` and writes an updated `live_failure` manifest with the new
`generated_records` count and cumulative rejection summary. Re-run the same command
until exit code is `0` or investigate rejection reasons in the manifest.

## Curated Manual Top-Up Mode

For the official 475/490 rescue case, use `--curated-top-up-file` to merge curated
synthetic examples into the existing `live_failure` dataset without any DeepSeek call.

**Curated mode invariants:**
- No teacher/API call
- Allowed only when `dataset_manifest.json` has `mode=live_failure` and `split_frozen=false`
- Curated records must pass the same parser, validator, PII, duplicate, and near-duplicate checks
- Curated records must match the currently missing official buckets only
- Current official rescue case is locked to `vehicle_related` + `vi` buckets only

**Curated file schema (`JSON array` or `{"examples":[...]}`):**

```json
[
  {
    "locale": "vi",
    "post_type": "lost",
    "category": "vehicle_related",
    "input_text": "That lac xe dap gap mau xanh de gan bai xe sau thu vien vao cuoi gio chieu.",
    "output": {
      "category": "vehicle_related"
    }
  }
]
```

**Exact curated top-up command:**

```powershell
.\backend\.venv\Scripts\python -m app.training.phase11d_a.prepare_category_dataset --curated-top-up-file D:\LNF_external_runs\phase11d_a\vehicle_related_vi_curated_topup.json
```

This command must finish with:
- `category_synth_validated_490.json` at exactly `490` records
- `dataset_manifest.json` with `validation_passed=true` and `split_frozen=true`
- `split_report.md` showing `392 / 49 / 49`

Curated mode rejects extra categories, wrong locale, wrong post type, wrong output JSON,
PII, names, first-person pronouns, duplicates, near-duplicates, and any record outside the
currently missing official buckets.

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

`--smoke-live-teacher`, `--dry-run`, `--live-teacher`, and `--resume-live-failure` are
mutually exclusive; pass exactly one at a time.
The `--target-per-category` guard still rejects any value other than `70` in all modes.
