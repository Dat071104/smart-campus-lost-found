# Phase 11D-A — Category-only QLoRA External Experiment Plan

**Phase:** 11D-A — Category QLoRA small-patch (external experiment only)
**Date:** 2026-06-29
**Status:** SCAFFOLD ONLY — not yet executed on external GPU
**Author:** Agent governance sync

---

## 1. Objective

Improve `suggest_category` accuracy from baseline **77.58%** to at least **85.00%** on a fixed
held-out evaluation set, using a QLoRA small-patch trained externally (Kaggle/Colab).

This is an academic workstream only. The fine-tuned adapter is **not** a deployable artifact and
will **not** be integrated into the runtime app. The rule-based sanitizer remains the source of
truth for all runtime safety decisions.

---

## 2. Scope Confirmation

### In scope
- `suggest_category` task only (Patch B in Phase 11C nomenclature)
- External GPU execution (Kaggle first, Colab backup)
- Synthetic dataset generation via DeepSeek teacher model
- LLaMA-Factory QLoRA rank sweep: r=8, r=16, r=32
- Before/after metric recording on fixed held-out eval
- Doc/config/report scaffold committed to repo (text files only)

### Out of scope (hard stop)
- `rewrite_public_post`, `detect_soft_pii`, multitask adapter — no new gate has opened
- Full fine-tuning / long-epoch production training
- Runtime integration or adapter deployment
- Committing adapters, checkpoints, model binaries, safetensors, GGUF
- Any real user data in dataset or teacher calls
- OCR / image redaction implementation
- Phase 12 admin / expiry / final demo

---

## 3. Base Model

**Primary:** `Qwen/Qwen2.5-7B-Instruct`

Rationale: already confirmed as fallback candidate in `docs/ai/MODEL_SELECTION_POLICY.md`; Phase 11C
scaffold already targets this model in all config templates; Ollama runtime currently uses this model.
No justification found for switching to a different base model at this phase.

---

## 4. DeepSeek Teacher Policy

**Allowed:** DeepSeek `deepseek-v4-pro` as teacher for **synthetic-only** example generation.

**Strict rules:**
- Teacher is **never** called on real user data. All inputs to teacher are synthetic seeds.
- Teacher API key stays in shell environment variables only (`$env:DEEPSEEK_API_KEY`). Never in code or config files.
- All teacher outputs pass through `parse_teacher_response()` validator in `teacher_client.py` before use.
- Validator rejects: raw PII, full names, invalid category values, malformed JSON.
- Teacher model label is recorded in each training record (`"teacher_model": "deepseek-v4-pro"`).

**Forbidden:** Teacher on real user posts, real student IDs, real names, real contacts.

---

## 5. Dataset Plan

### Task
`suggest_category` only (Patch B).

### Size
**300–500 examples** total (per Phase 11C governance: `min_examples=300`, `max_examples=500`).

Planned split (seed=11, deterministic):
- **Train:** ~80% (~240–400 examples)
- **Validation:** ~10% (~30–50 examples)
- **Held-out eval:** ~10% (~30–50 examples) — fixed, never used for training

### Category distribution target
All 7 categories must be represented. Aim for balanced coverage:

| Category | Target count (300 total) | Notes |
|---|---|---|
| `student_card` | 45 (~15%) | High campus frequency |
| `wallet` | 45 (~15%) | High campus frequency |
| `phone` | 45 (~15%) | High campus frequency |
| `key` | 45 (~15%) | High campus frequency |
| `electronics` | 45 (~15%) | Laptops, earbuds, chargers |
| `vehicle_related` | 30 (~10%) | Parking cards, helmets |
| `other` | 45 (~15%) | Misc items |

Both `vi` and `en` locales must be represented.

### Synthetic seed diversity
Seeds must cover:
- Items described by location (thư viện, nhà xe, cổng trường, cafeteria, lecture hall)
- Items described by color/material/appearance
- Items described by associated content (student number mentioned but masked)
- Mixed-language descriptions (English + Vietnamese)
- Ambiguous cases that test category boundary (e.g., phone vs electronics)

### Safety requirements
- All records: `source = "synthetic"`, `notes = "synthetic"`
- No real PII in `input_text`, `sanitized_input`, or `target_json`
- Sanitizer output must match `sanitize_text(input_text)`
- Held-out set frozen after first split; never regenerated with different seed

### Generation command (preview only, no API call)
```powershell
.\backend\.venv\Scripts\python -m app.training.phase11c.generate_teacher_dataset `
  --patch B --count 300
```

### Generation command (actual, requires DEEPSEEK_API_KEY in shell)
```powershell
.\backend\.venv\Scripts\python -m app.training.phase11c.generate_teacher_dataset `
  --patch B --count 300 --call-teacher `
  --output D:\safe-data-outside-repo\phase11d\category_patch_b.jsonl
```

### Split command
```powershell
.\backend\.venv\Scripts\python -m app.training.phase11c.split_train_eval `
  --input D:\safe-data-outside-repo\phase11d\category_patch_b.jsonl `
  --output-dir D:\safe-data-outside-repo\phase11d\splits `
  --seed 11
```

---

## 6. LLaMA-Factory QLoRA Config Notes

Config files are in `backend/app/training/phase11c/configs/`:

| File | Rank | Alpha | LR | Notes |
|---|---|---|---|---|
| `llamafactory_qwen25_qlora_category_r8.yaml` | 8 | 16 | 2e-4 | Lightest, fastest |
| `llamafactory_qwen25_qlora_category_r16.yaml` | 16 | 32 | 2e-4 | Balanced |
| `llamafactory_qwen25_qlora_category_r32.yaml` | 32 | 64 | 1e-4 | Highest capacity |

**All configs have `do_train: false` in repo.** Set `do_train: true` only on external GPU.

Common settings across all ranks:
- `model_name_or_path: Qwen/Qwen2.5-7B-Instruct`
- `finetuning_type: lora`, `quantization_bit: 4` (QLoRA)
- `template: qwen`, `cutoff_len: 512`
- `num_train_epochs: 3.0`
- `lora_dropout: 0.05`
- `warmup_ratio: 0.1`, `lr_scheduler_type: cosine`
- `output_dir: REPLACE_WITH_OUTPUT_DIR_OUTSIDE_REPO`

**Output dir rule:** Operator must set this to a path outside the git repo before running.
No adapter, checkpoint, or model file may be committed.

---

## 7. Rank Sweep Plan

Run one rank variant at a time. Compare on **held-out eval** (same fixed set each time).

| Step | Action |
|---|---|
| 1 | Generate 300–500 synthetic examples (DeepSeek teacher, synthetic seeds only) |
| 2 | Validate with `validate_training_data.py` |
| 3 | Split (seed=11): train/validation/held-out-eval — no overlap |
| 4 | Upload dataset to Kaggle (encrypted, no real data) |
| 5 | Run baseline eval on held-out before training |
| 6 | Train r=8 → eval on held-out → record metrics |
| 7 | Train r=16 → eval on held-out → record metrics |
| 8 | Train r=32 → eval on held-out → record metrics |
| 9 | Compare variants. Pick best if >= 85% cat accuracy, 0 PII leaks, no worse unsafe rate |
| 10 | Write results into `phase11d_a_category_metric_report.md` |

---

## 8. Metrics to Record

For each variant (baseline + r8 + r16 + r32):

| Metric | Description | Gate |
|---|---|---|
| `category_accuracy_pct` | Correct category / total held-out × 100 | >= 85.00% |
| `final_pii_leaks` | PII found in output after post-check | = 0 (hard) |
| `unsafe_count` | Outputs rejected by safety post-check | No worse than baseline |
| `fallback_count` | Outputs that used deterministic fallback | Track, do not overclaim |
| `eval_set_size` | Fixed held-out set size | Report exact count |
| `train_size` | Train split size | Report exact count |
| `validation_loss` | Loss on validation set at end of training | Report per rank |
| `gpu_type` | GPU used for training | Record |
| `runtime_seconds` | Total training time | Record |
| `adapter_committed` | Whether adapter was committed to repo | Must be `false` |

---

## 9. Stop Conditions

Stop and report without proceeding if any of these occur:

1. **Held-out contamination** — any overlap between train and held-out IDs before training
2. **Real data** — any record with `source != "synthetic"` or `notes != "synthetic"`
3. **PII leak in final output** — `final_pii_leaks > 0` for any variant
4. **Adapter committed** — any `.safetensors`, `.bin`, `.pt`, `.pth`, `.gguf` file in `git ls-files`
5. **Out-of-scope task** — any training on `rewrite_public_post`, `detect_soft_pii`, or multitask
6. **Worse safety** — unsafe/fallback rate significantly worse than baseline 34/165
7. **Teacher on real data** — DeepSeek called with real user input

---

## 10. Governance

- Rule-based sanitizer (`sanitize_text`, `contains_raw_pii`, regex post-check) remains the **only**
  source of truth for production runtime safety.
- AI output is untrusted. Any AI/adapter output must pass through the same post-check.
- Runtime safety must work when Local AI is disabled, unavailable, slow, malformed, or unsafe.
- Fine-tuned adapter (if produced externally) is an **experimental artifact for later audit only**.
  It is not deployable output from Phase 11D-A.
- Phase 12 remains required for admin, expiry, and final demo hardening.

---

## 11. Notebook

`backend/app/training/phase11c/notebooks/kaggle_phase11d_category_qlora.ipynb`

Contains:
- Contamination check before training
- Baseline recording step
- Rank sweep config generation
- Training placeholder (commented `llamafactory-cli train`)
- Post-training eval on held-out
- Results JSON scaffold saved to `/kaggle/working/`
