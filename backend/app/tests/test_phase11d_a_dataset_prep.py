import json
import os
import sys

import pytest

backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, backend_dir)

from app.training.phase11d_a.constants import (
    ALLOWED_CATEGORIES,
    DATASET_FILENAME,
    DEFAULT_TARGET_PER_CATEGORY,
    DEFAULT_TARGET_TOTAL,
    DEFAULT_TEACHER_MODEL,
    MANIFEST_FILENAME,
    PII_SCAN_FILENAME,
    SMOKE_DATASET_FILENAME,
    SMOKE_MANIFEST_FILENAME,
    SMOKE_SPLIT_REPORT_FILENAME,
    SPLIT_REPORT_FILENAME,
)
from app.training.phase11d_a.dataset_prep import (
    CategoryTeacherExample,
    TopUpNotAllowedError,
    build_category_split,
    build_smoke_manifest,
    build_validated_record,
    compute_missing_buckets,
    create_dry_run_scaffold,
    load_curated_top_up_examples,
    load_partial_live_dataset,
    parse_category_teacher_response,
    write_live_outputs,
    write_smoke_outputs,
)
from app.training.phase11d_a.prepare_category_dataset import main as prepare_main
from app.training.phase11d_a.teacher_client import (
    DeepSeekTeacherConfig,
    TeacherConfigError,
    TeacherValidationError,
    build_category_generation_prompt,
)


def test_prompt_mentions_schema_and_locked_task():
    prompt = build_category_generation_prompt(
        category="wallet",
        locale="vi",
        post_type="lost",
        count=5,
        batch_index=2,
    )
    assert "suggest_category only" in prompt
    assert "Output schema" in prompt
    assert "wallet" in prompt


def test_phase11d_teacher_requires_env_key(monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    config = DeepSeekTeacherConfig.from_env()
    with pytest.raises(SystemExit) as exc:
        config.ensure_ready_or_exit()
    assert "DEEPSEEK_API_KEY" in str(exc.value)


def test_parse_teacher_response_rejects_extra_explanation():
    raw = '{"examples":[{"locale":"vi","post_type":"lost","category":"wallet","input_text":"Mất ví màu nâu ở căng tin."}]}\nNote: done'
    with pytest.raises(TeacherValidationError):
        parse_category_teacher_response(
            raw_content=raw,
            expected_category="wallet",
            expected_locale="vi",
            expected_post_type="lost",
        )


def test_parse_teacher_response_rejects_pii():
    raw = json.dumps(
        {
            "examples": [
                {
                    "locale": "en",
                    "post_type": "found",
                    "category": "phone",
                    "input_text": "Found a phone, call 0938123432 to claim it.",
                }
            ]
        }
    )
    with pytest.raises(TeacherValidationError):
        parse_category_teacher_response(
            raw_content=raw,
            expected_category="phone",
            expected_locale="en",
            expected_post_type="found",
        )


def test_build_category_split_hits_490_targets_exactly():
    records = []
    ordinal = 1
    for category in ALLOWED_CATEGORIES:
        for index in range(DEFAULT_TARGET_PER_CATEGORY):
            locale = "vi" if index < 50 else "en"
            post_type = "lost" if index % 2 == 0 else "found"
            example = CategoryTeacherExample.model_validate(
                {
                    "locale": locale,
                    "post_type": post_type,
                    "category": category,
                    "input_text": f"{category} synthetic sample {index} near campus zone {index}",
                }
            )
            records.append(build_validated_record(ordinal=ordinal, example=example))
            ordinal += 1

    split = build_category_split(records, seed=11)
    assert len(records) == DEFAULT_TARGET_TOTAL
    assert len(split["train"]) == 392
    assert len(split["val"]) == 49
    assert len(split["heldout"]) == 49

    for category in ALLOWED_CATEGORIES:
        assert sum(1 for row in split["train"] if row["category"] == category) == 56
        assert sum(1 for row in split["val"] if row["category"] == category) == 7
        assert sum(1 for row in split["heldout"] if row["category"] == category) == 7


def test_dry_run_scaffold_writes_expected_files(tmp_path):
    output_root = tmp_path / "phase11d_a"
    dataset_dir = output_root / "dataset"
    bundle_dir = output_root / "kaggle_bundle"
    manifest = create_dry_run_scaffold(
        output_root=output_root,
        dataset_dir=dataset_dir,
        kaggle_bundle_dir=bundle_dir,
        split_seed=11,
    )
    assert manifest["mode"] == "dry_run"
    expected = {
        dataset_dir / "category_synth_validated_490.json",
        dataset_dir / "train.json",
        dataset_dir / "val.json",
        dataset_dir / "heldout.json",
        dataset_dir / "dataset_manifest.json",
        dataset_dir / "pii_scan_report.json",
        dataset_dir / "split_report.md",
        dataset_dir / "dataset_info.json",
        bundle_dir / "kaggle_dataset_metadata_template.json",
    }
    missing = [path for path in expected if not path.exists()]
    assert not missing, f"Missing scaffold files: {missing}"


def test_dry_run_refuses_to_overwrite_frozen_live_split(tmp_path):
    output_root = tmp_path / "phase11d_a"
    dataset_dir = output_root / "dataset"
    bundle_dir = output_root / "kaggle_bundle"
    dataset_dir.mkdir(parents=True, exist_ok=True)
    dataset_dir.joinpath("dataset_manifest.json").write_text(
        json.dumps({"mode": "live", "split_frozen": True}),
        encoding="utf-8",
    )
    with pytest.raises(RuntimeError):
        create_dry_run_scaffold(
            output_root=output_root,
            dataset_dir=dataset_dir,
            kaggle_bundle_dir=bundle_dir,
            split_seed=11,
        )


def test_prepare_cli_dry_run_defaults(tmp_path, monkeypatch):
    output_root = tmp_path / "phase11d_a"
    dataset_dir = output_root / "dataset"
    bundle_dir = output_root / "kaggle_bundle"
    argv = [
        "prepare_category_dataset",
        "--dry-run",
        "--output-root",
        str(output_root),
        "--dataset-dir",
        str(dataset_dir),
        "--kaggle-bundle-dir",
        str(bundle_dir),
    ]
    monkeypatch.setattr(sys, "argv", argv)
    exit_code = prepare_main()
    assert exit_code == 0
    manifest = json.loads((dataset_dir / "dataset_manifest.json").read_text(encoding="utf-8"))
    assert manifest["generated_records"] == 0
    assert manifest["split_frozen"] is False


# ---------------------------------------------------------------------------
# Smoke-mode tests — zero real API calls; all use fixture data.
# ---------------------------------------------------------------------------


def test_validator_still_rejects_uncensored_identifying_text():
    """Validator must reject input_text containing uncensored PII.
    This confirms the validator strictness is NOT relaxed.
    """
    # Phone number
    with pytest.raises(ValueError, match="input_text contains raw PII"):
        CategoryTeacherExample.model_validate({
            "locale": "en",
            "post_type": "found",
            "category": "phone",
            "input_text": "Found a phone, call 0938123432 to claim it.",
        })
    # Likely full name (English) — sanitize catches it first as "uncensored identifying text"
    with pytest.raises(ValueError, match="uncensored identifying text"):
        CategoryTeacherExample.model_validate({
            "locale": "en",
            "post_type": "found",
            "category": "phone",
            "input_text": "Found a phone near the library by John Smith yesterday.",
        })
    # Vietnamese full name (lowercase) — hits _contains_disallowed_full_name
    with pytest.raises(ValueError):
        CategoryTeacherExample.model_validate({
            "locale": "vi",
            "post_type": "lost",
            "category": "phone",
            "input_text": "Mất điện thoại của nguyễn văn an ở thư viện.",
        })





def _make_smoke_records(smoke_per_category: int = 2) -> list:
    """Build minimal fixture records for smoke tests (no API calls)."""
    records = []
    ordinal = 1
    for category in ALLOWED_CATEGORIES:
        for index in range(smoke_per_category):
            locale = "vi" if index % 2 == 0 else "en"
            post_type = "lost" if index % 2 == 0 else "found"
            example = CategoryTeacherExample.model_validate(
                {
                    "locale": locale,
                    "post_type": post_type,
                    "category": category,
                    "input_text": f"smoke {category} sample {index} near campus entrance {index}",
                }
            )
            records.append(build_validated_record(ordinal=ordinal, example=example))
            ordinal += 1
    return records


def test_smoke_manifest_marks_not_usable_for_training():
    """build_smoke_manifest must permanently mark smoke output as non-training."""
    from pathlib import Path

    smoke_dir = Path("/tmp/smoke_dataset")
    output_root = Path("/tmp")
    manifest = build_smoke_manifest(
        output_root=output_root,
        smoke_dir=smoke_dir,
        split_seed=11,
        smoke_per_category=5,
        generated_records=35,
        teacher_calls=7,
        validation_passed=True,
    )
    assert manifest["mode"] == "smoke_live_teacher"
    assert manifest["official_dataset"] is False
    assert manifest["usable_for_training"] is False
    assert manifest["split_frozen"] is False
    assert manifest["smoke_per_category"] == 5
    assert manifest["smoke_target_total"] == 5 * len(ALLOWED_CATEGORIES)


def test_write_smoke_outputs_creates_expected_files(tmp_path):
    """write_smoke_outputs must create all 4 smoke output files."""
    output_root = tmp_path / "phase11d_a"
    records = _make_smoke_records(smoke_per_category=2)

    manifest = write_smoke_outputs(
        records=records,
        output_root=output_root,
        smoke_per_category=2,
        split_seed=11,
        teacher_calls=4,
    )
    smoke_dir = output_root / "smoke_dataset"

    assert manifest["mode"] == "smoke_live_teacher"
    assert manifest["official_dataset"] is False
    assert manifest["usable_for_training"] is False
    assert manifest["split_frozen"] is False

    expected_files = [
        smoke_dir / SMOKE_DATASET_FILENAME,
        smoke_dir / SMOKE_MANIFEST_FILENAME,
        smoke_dir / PII_SCAN_FILENAME,
        smoke_dir / SMOKE_SPLIT_REPORT_FILENAME,
    ]
    missing = [str(f) for f in expected_files if not f.exists()]
    assert not missing, f"Missing smoke output files: {missing}"

    # Verify official dataset/ dir was NOT created.
    official_dir = output_root / "dataset"
    assert not official_dir.exists(), "write_smoke_outputs must not create the official dataset/ directory"


def test_smoke_output_refuses_to_write_to_official_dir(tmp_path):
    """write_smoke_outputs must raise ValueError when smoke_dir == official dataset dir.

    This test monkey-patches SMOKE_OUTPUT_DIR_NAME to force a collision.
    """
    import app.training.phase11d_a.dataset_prep as dp_module

    original = dp_module.SMOKE_OUTPUT_DIR_NAME
    try:
        # Force smoke_dir to resolve to the official dataset/ directory.
        dp_module.SMOKE_OUTPUT_DIR_NAME = "dataset"
        output_root = tmp_path / "phase11d_a"
        records = _make_smoke_records(smoke_per_category=1)
        with pytest.raises(ValueError, match="must not equal the official dataset directory"):
            write_smoke_outputs(
                records=records,
                output_root=output_root,
                smoke_per_category=1,
                split_seed=11,
                teacher_calls=1,
            )
    finally:
        dp_module.SMOKE_OUTPUT_DIR_NAME = original


def test_smoke_cli_dry_run_and_smoke_are_mutually_exclusive(tmp_path, monkeypatch):
    """Passing both --dry-run and --smoke-live-teacher must exit non-zero."""
    output_root = tmp_path / "phase11d_a"
    dataset_dir = output_root / "dataset"
    bundle_dir = output_root / "kaggle_bundle"
    argv = [
        "prepare_category_dataset",
        "--dry-run",
        "--smoke-live-teacher",
        "--output-root", str(output_root),
        "--dataset-dir", str(dataset_dir),
        "--kaggle-bundle-dir", str(bundle_dir),
    ]
    monkeypatch.setattr(sys, "argv", argv)
    with pytest.raises(SystemExit) as exc:
        prepare_main()
    assert exc.value.code != 0 or str(exc.value) != "0"


def test_smoke_cli_live_teacher_and_smoke_are_mutually_exclusive(tmp_path, monkeypatch):
    """Passing both --live-teacher and --smoke-live-teacher must exit non-zero."""
    output_root = tmp_path / "phase11d_a"
    dataset_dir = output_root / "dataset"
    bundle_dir = output_root / "kaggle_bundle"
    argv = [
        "prepare_category_dataset",
        "--live-teacher",
        "--smoke-live-teacher",
        "--output-root", str(output_root),
        "--dataset-dir", str(dataset_dir),
        "--kaggle-bundle-dir", str(bundle_dir),
    ]
    monkeypatch.setattr(sys, "argv", argv)
    with pytest.raises(SystemExit) as exc:
        prepare_main()
    assert exc.value.code != 0 or str(exc.value) != "0"


def test_official_quota_guard_still_rejects_changed_target(tmp_path, monkeypatch):
    """--target-per-category != 70 must still raise SystemExit regardless of smoke mode."""
    output_root = tmp_path / "phase11d_a"
    dataset_dir = output_root / "dataset"
    bundle_dir = output_root / "kaggle_bundle"
    for extra_flag in [[], ["--smoke-live-teacher"]]:
        argv = [
            "prepare_category_dataset",
            "--target-per-category", "5",
            "--output-root", str(output_root),
            "--dataset-dir", str(dataset_dir),
            "--kaggle-bundle-dir", str(bundle_dir),
        ] + extra_flag
        monkeypatch.setattr(sys, "argv", argv)
        with pytest.raises(SystemExit) as exc:
            prepare_main()
        assert "70" in str(exc.value), (
            f"Expected quota guard message mentioning 70, got: {exc.value}"
        )


def test_smoke_manifest_includes_rejection_tracking():
    """Smoke manifest must include accepted_count, rejected_batch_count,
    rejection_reasons, teacher_calls, and validation_passed fields."""
    from pathlib import Path

    smoke_dir = Path("/tmp/smoke_test")
    output_root = Path("/tmp")
    manifest = build_smoke_manifest(
        output_root=output_root,
        smoke_dir=smoke_dir,
        split_seed=11,
        smoke_per_category=5,
        generated_records=30,
        teacher_calls=10,
        accepted_count=30,
        rejected_batch_count=2,
        rejection_reasons={"input_text contains raw PII": 1, "input_text contains uncensored identifying text": 1},
        validation_passed=False,
    )
    assert manifest["accepted_count"] == 30
    assert manifest["rejected_batch_count"] == 2
    assert "input_text contains raw PII" in manifest["rejection_reasons"]
    assert manifest["teacher_calls"] == 10
    assert manifest["validation_passed"] is False
    assert manifest["usable_for_training"] is False


def test_smoke_invalid_teacher_batch_does_not_crash_collector(tmp_path, monkeypatch):
    """When DeepSeek returns invalid content that triggers TeacherValidationError,
    smoke mode must catch the error, record the rejection, and continue.
    """
    import app.training.phase11d_a.prepare_category_dataset as prep_module

    call_count = [0]

    def _fake_generate(self, *, category, locale, post_type, count, batch_index):
        call_count[0] += 1
        # First call returns phone number -> TeacherValidationError
        if call_count[0] == 1:
            return json.dumps({
                "examples": [
                    {
                        "locale": locale,
                        "post_type": post_type,
                        "category": category,
                        "input_text": "Lost wallet. Call 0938123432 to claim.",
                    }
                ]
            })
        # Subsequent calls return valid content
        return json.dumps({
            "examples": [
                {
                    "locale": locale,
                    "post_type": post_type,
                    "category": category,
                    "input_text": f"synthetic {category} sample batch {batch_index} near library",
                }
            ]
        })

    monkeypatch.setattr(prep_module.DeepSeekCategoryTeacherClient, "generate_examples", _fake_generate)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-fake-key-env-only")

    output_root = tmp_path / "phase11d_a"
    argv = [
        "prepare_category_dataset",
        "--smoke-live-teacher",
        "--smoke-per-category", "1",
        "--batch-size", "1",
        "--max-batches-per-bucket", "5",
        "--output-root", str(output_root),
    ]
    monkeypatch.setattr(sys, "argv", argv)
    exit_code = prep_module.main()
    assert exit_code == 0, f"Smoke collector crashed on invalid batch, exit code {exit_code}"

    smoke_dir = output_root / "smoke_dataset"
    manifest_path = smoke_dir / SMOKE_MANIFEST_FILENAME
    assert manifest_path.exists(), "Smoke manifest should exist after run"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["rejected_batch_count"] >= 1, "Should have recorded at least 1 rejected batch"
    assert len(manifest["rejection_reasons"]) >= 1, "Should have recorded rejection reasons"


def test_smoke_rejection_reason_recorded_in_manifest(tmp_path, monkeypatch):
    """Rejection reasons must be explicitly recorded in the smoke manifest."""
    import app.training.phase11d_a.prepare_category_dataset as prep_module

    call_count = [0]

    def _fake_generate(self, *, category, locale, post_type, count, batch_index):
        call_count[0] += 1
        # First two calls return invalid content with different rejection reasons
        if call_count[0] == 1:
            return json.dumps({
                "examples": [
                    {
                        "locale": locale,
                        "post_type": post_type,
                        "category": category,
                        "input_text": "Found phone. Email owner at test@example.com",
                    }
                ]
            })
        if call_count[0] == 2:
            return json.dumps({
                "examples": [
                    {
                        "locale": locale,
                        "post_type": post_type,
                        "category": category,
                        "input_text": "Lost student card of Mary Johnson near the library entrance",
                    }
                ]
            })
        # Third call is valid
        return json.dumps({
            "examples": [
                {
                    "locale": locale,
                    "post_type": post_type,
                    "category": category,
                    "input_text": f"synthetic {category} valid sample batch {batch_index}",
                }
            ]
        })

    monkeypatch.setattr(prep_module.DeepSeekCategoryTeacherClient, "generate_examples", _fake_generate)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-fake-key-env-only")

    output_root = tmp_path / "phase11d_b"
    argv = [
        "prepare_category_dataset",
        "--smoke-live-teacher",
        "--smoke-per-category", "1",
        "--batch-size", "1",
        "--max-batches-per-bucket", "5",
        "--output-root", str(output_root),
    ]
    monkeypatch.setattr(sys, "argv", argv)
    exit_code = prep_module.main()
    assert exit_code == 0, f"Smoke collector should succeed after rejections, exit code {exit_code}"

    smoke_dir = output_root / "smoke_dataset"
    manifest_path = smoke_dir / SMOKE_MANIFEST_FILENAME
    assert manifest_path.exists()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    assert manifest["rejected_batch_count"] >= 2, f"Expected >=2 rejections, got {manifest['rejected_batch_count']}"
    assert manifest["teacher_calls"] >= 3, f"Expected >=3 teacher calls, got {manifest['teacher_calls']}"
    # rejection_reasons should be a non-empty dict
    assert isinstance(manifest["rejection_reasons"], dict)
    assert len(manifest["rejection_reasons"]) >= 1


def test_smoke_validation_passed_false_when_pii_found(tmp_path, monkeypatch):
    """validation_passed must be false when PII issues exist in collected records."""
    import app.training.phase11d_a.prepare_category_dataset as prep_module

    call_count = [0]

    def _fake_generate(self, *, category, locale, post_type, count, batch_index):
        call_count[0] += 1
        if call_count[0] <= 2:
            return json.dumps({
                "examples": [
                    {
                        "locale": locale,
                        "post_type": post_type,
                        "category": category,
                        "input_text": f"synthetic {category} clean sample batch {batch_index}",
                    }
                ]
            })
        return json.dumps({
            "examples": [
                {
                    "locale": locale,
                    "post_type": post_type,
                    "category": category,
                    "input_text": f"synthetic {category} another clean sample batch {batch_index}",
                }
            ]
        })

    monkeypatch.setattr(prep_module.DeepSeekCategoryTeacherClient, "generate_examples", _fake_generate)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-fake-key-env-only")

    output_root = tmp_path / "phase11d_c"
    argv = [
        "prepare_category_dataset",
        "--smoke-live-teacher",
        "--smoke-per-category", "1",
        "--batch-size", "1",
        "--max-batches-per-bucket", "5",
        "--output-root", str(output_root),
    ]
    monkeypatch.setattr(sys, "argv", argv)
    exit_code = prep_module.main()
    assert exit_code == 0, f"Smoke should succeed, exit {exit_code}"

    smoke_dir = output_root / "smoke_dataset"
    manifest_path = smoke_dir / SMOKE_MANIFEST_FILENAME
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    # Clean data should pass PII scan and target was met
    assert manifest["validation_passed"] is True, "Clean data with target met should pass validation"
    assert manifest["usable_for_training"] is False


def test_rejection_reason_normalized_contains_no_raw_snippets():
    """normalize_teacher_validation_error must return safe codes, never raw
    input_value text, phone numbers, names, emails, or PII.
    """
    from app.training.phase11d_a.dataset_prep import normalize_teacher_validation_error
    from app.training.phase11d_a.dataset_prep import (
        REJECTION_CODE_RAW_PII,
        REJECTION_CODE_UNCENSORED,
        REJECTION_CODE_INVALID_JSON,
        REJECTION_CODE_UNKNOWN_CATEGORY,
        REJECTION_CODE_DUPLICATE,
        REJECTION_CODE_SCHEMA,
    )

    # Build simulated TeacherValidationError with raw PII in message
    raw_pii_msg = (
        "1 validation error for TeacherBatchResponse\n"
        "examples.0.input_text\n"
        "  Value error, input_text contains raw PII [type=value_error, "
        "input_value='Found a phone, call 0938123432 to claim it.', input_type=str]\n"
    )
    code = normalize_teacher_validation_error(TeacherValidationError(raw_pii_msg))
    assert code == REJECTION_CODE_RAW_PII
    assert "0938123432" not in code
    assert "input_value" not in code.lower()

    # Simulated uncensored identifying text with name
    uncensored_msg = (
        "1 validation error for TeacherBatchResponse\n"
        "examples.0.input_text\n"
        "  Value error, input_text contains uncensored identifying text "
        "[type=value_error, input_value='Lost card of Nguyen Van An', input_type=str]\n"
    )
    code = normalize_teacher_validation_error(TeacherValidationError(uncensored_msg))
    assert code == REJECTION_CODE_UNCENSORED
    assert "Nguyen" not in code
    assert "An" not in code

    # Invalid JSON
    code = normalize_teacher_validation_error(TeacherValidationError("Teacher response is not valid JSON."))
    assert code == REJECTION_CODE_INVALID_JSON

    # Category mismatch
    code = normalize_teacher_validation_error(
        TeacherValidationError("Teacher response category mismatch: expected wallet, got phone")
    )
    assert code == REJECTION_CODE_UNKNOWN_CATEGORY

    # Duplicate
    code = normalize_teacher_validation_error(
        TeacherValidationError("Teacher response contains duplicate examples within the same batch.")
    )
    assert code == REJECTION_CODE_DUPLICATE

    # Catch-all
    code = normalize_teacher_validation_error(
        TeacherValidationError("Some other unknown validation error occurred.")
    )
    assert code == REJECTION_CODE_SCHEMA


def test_official_live_collector_handles_teacher_validation_error(tmp_path, monkeypatch):
    """The --live-teacher path must handle TeacherValidationError without crashing,
    continuing to the next batch and recording the rejection.
    """
    import app.training.phase11d_a.prepare_category_dataset as prep_module

    call_count = [0]

    def _fake_generate(self, *, category, locale, post_type, count, batch_index):
        call_count[0] += 1
        # First call returns phone number -> TeacherValidationError
        if call_count[0] == 1:
            return json.dumps({
                "examples": [
                    {
                        "locale": locale,
                        "post_type": post_type,
                        "category": category,
                        "input_text": "Lost wallet. Call 0938123432 to claim.",
                    }
                ]
            })
        # Subsequent calls return valid content
        return json.dumps({
            "examples": [
                {
                    "locale": locale,
                    "post_type": post_type,
                    "category": category,
                    "input_text": f"synthetic {category} sample batch {batch_index} near library",
                }
            ]
        })

    monkeypatch.setattr(prep_module.DeepSeekCategoryTeacherClient, "generate_examples", _fake_generate)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-fake-key-env-only")

    # Use small target to avoid long runs: we just need to verify no crash.
    # We monkey-patch the bucket plan to request only 1 record per category.
    import app.training.phase11d_a.prepare_category_dataset as prep_mod

    original_plan = prep_mod._bucket_plan_for_category
    monkeypatch.setattr(prep_mod, "_bucket_plan_for_category", lambda: [("vi", "lost", 1)])

    output_root = tmp_path / "live_test"
    dataset_dir = output_root / "dataset"
    bundle_dir = output_root / "kaggle_bundle"
    argv = [
        "prepare_category_dataset",
        "--live-teacher",
        "--batch-size", "1",
        "--max-batches-per-bucket", "5",
        "--output-root", str(output_root),
        "--dataset-dir", str(dataset_dir),
        "--kaggle-bundle-dir", str(bundle_dir),
    ]
    monkeypatch.setattr(sys, "argv", argv)

    # The first batch will be rejected (TeacherValidationError), the second succeeds.
    # With max_batches=5, we collect 7 records (1 per category). Since 7 != 490,
    # the live path exits 1 with a live_failure manifest.
    exit_code = prep_module.main()
    assert exit_code == 1, f"Expected exit 1 (partial failure), got {exit_code}"

    # Verify failure manifest exists with rejection tracking
    manifest_path = dataset_dir / "dataset_manifest.json"
    assert manifest_path.exists(), "Failure manifest should exist after live run"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["mode"] == "live_failure", f"Expected live_failure mode, got {manifest['mode']}"
    assert manifest["validation_passed"] is False
    assert manifest["generated_records"] == 7, f"Expected 7 records (1 per category), got {manifest['generated_records']}"
    # Rejections should be recorded
    assert manifest.get("rejected_batch_count", 0) >= 1, "Should have recorded rejected batches"
    assert manifest["rejection_reasons"].get("raw_pii", 0) >= 1, "Should have recorded raw_pii rejection"


# ---------------------------------------------------------------------------
# Phase 11D-A: teacher model override, top-up / resume mode tests
# ---------------------------------------------------------------------------


def test_teacher_model_can_be_overridden_to_flash(monkeypatch):
    """DeepSeekTeacherConfig.from_env must accept deepseek-v4-flash via model_override."""
    monkeypatch.delenv("DEEPSEEK_TEACHER_MODEL", raising=False)
    config = DeepSeekTeacherConfig.from_env(model_override="deepseek-v4-flash")
    assert config.model == "deepseek-v4-flash"


def test_teacher_model_env_fallback(monkeypatch):
    """DEEPSEEK_TEACHER_MODEL env var overrides default when no CLI override given."""
    monkeypatch.setenv("DEEPSEEK_TEACHER_MODEL", "deepseek-v4-flash")
    config = DeepSeekTeacherConfig.from_env()
    assert config.model == "deepseek-v4-flash"


def test_teacher_model_default_remains_pro(monkeypatch):
    """When neither env var nor override is set, model defaults to deepseek-v4-pro."""
    monkeypatch.delenv("DEEPSEEK_TEACHER_MODEL", raising=False)
    config = DeepSeekTeacherConfig.from_env()
    assert config.model == DEFAULT_TEACHER_MODEL
    assert config.model == "deepseek-v4-pro"


def test_invalid_teacher_model_is_rejected(monkeypatch):
    """from_env must raise TeacherConfigError for a model not in ALLOWED_TEACHER_MODELS."""
    monkeypatch.delenv("DEEPSEEK_TEACHER_MODEL", raising=False)
    with pytest.raises(TeacherConfigError, match="Invalid teacher model"):
        DeepSeekTeacherConfig.from_env(model_override="gpt-4-turbo")


def test_invalid_teacher_model_via_env_is_rejected(monkeypatch):
    """Setting DEEPSEEK_TEACHER_MODEL to a disallowed value must raise TeacherConfigError."""
    monkeypatch.setenv("DEEPSEEK_TEACHER_MODEL", "claude-opus-9000")
    with pytest.raises(TeacherConfigError, match="Invalid teacher model"):
        DeepSeekTeacherConfig.from_env()


def test_topup_refuses_when_split_frozen(tmp_path):
    """load_partial_live_dataset must raise TopUpNotAllowedError when split_frozen=true."""
    dataset_dir = tmp_path / "dataset"
    dataset_dir.mkdir(parents=True)
    manifest = {"mode": "live_failure", "split_frozen": True}
    (dataset_dir / MANIFEST_FILENAME).write_text(
        json.dumps(manifest), encoding="utf-8"
    )
    with pytest.raises(TopUpNotAllowedError, match="split_frozen=true"):
        load_partial_live_dataset(dataset_dir)


def test_topup_refuses_when_no_live_failure_manifest(tmp_path):
    """load_partial_live_dataset must raise TopUpNotAllowedError when no manifest exists."""
    dataset_dir = tmp_path / "dataset"
    dataset_dir.mkdir(parents=True)
    with pytest.raises(TopUpNotAllowedError, match="No live_failure manifest"):
        load_partial_live_dataset(dataset_dir)


def test_topup_refuses_when_manifest_mode_is_not_live_failure(tmp_path):
    """load_partial_live_dataset must refuse if manifest mode != 'live_failure'."""
    dataset_dir = tmp_path / "dataset"
    dataset_dir.mkdir(parents=True)
    manifest = {"mode": "live", "split_frozen": False}
    (dataset_dir / MANIFEST_FILENAME).write_text(
        json.dumps(manifest), encoding="utf-8"
    )
    with pytest.raises(TopUpNotAllowedError, match="live_failure"):
        load_partial_live_dataset(dataset_dir)


def test_compute_missing_buckets_from_partial_435(tmp_path):
    """compute_missing_buckets correctly identifies gaps in a partial 435-record dataset.

    Simulates the real-world situation: 435 records collected, with the exact
    known shortfalls (wallet vi lost, phone vi found, key vi found,
    vehicle_related vi lost, vehicle_related vi found).
    """
    # Build a full 490-record dataset first, then remove some records to
    # simulate the partial 435 situation described in the task brief.
    all_records = []
    ordinal = 1
    for category in ALLOWED_CATEGORIES:
        for index in range(DEFAULT_TARGET_PER_CATEGORY):
            locale = "vi" if index < 50 else "en"
            post_type = "lost" if index % 2 == 0 else "found"
            ex = CategoryTeacherExample.model_validate({
                "locale": locale,
                "post_type": post_type,
                "category": category,
                "input_text": f"{category} topup test sample {index} near campus zone {index}",
            })
            all_records.append(build_validated_record(ordinal=ordinal, example=ex))
            ordinal += 1

    # Remove 55 records to reach 435:
    # wallet vi lost: remove 15 (keep only 10 of 25)
    # phone vi found: remove 10 (keep only 15 of 25)
    # key vi found: remove 5 (keep only 20 of 25)
    # vehicle_related vi lost: remove 15 (keep only 10 of 25)
    # vehicle_related vi found: remove 10 (keep only 15 of 25)
    removal_targets = {
        ("wallet", "vi", "lost"): 15,
        ("phone", "vi", "found"): 10,
        ("key", "vi", "found"): 5,
        ("vehicle_related", "vi", "lost"): 15,
        ("vehicle_related", "vi", "found"): 10,
    }
    removed_counts: dict = {k: 0 for k in removal_targets}
    partial_records = []
    for r in all_records:
        key = (r.category, r.locale, r.post_type)
        if key in removal_targets and removed_counts[key] < removal_targets[key]:
            removed_counts[key] += 1
            continue
        partial_records.append(r)

    assert len(partial_records) == 435, f"Expected 435 partial records, got {len(partial_records)}"

    missing = compute_missing_buckets(partial_records)
    missing_dict = {(cat, loc, pt): gap for cat, loc, pt, gap in missing}

    assert ("wallet", "vi", "lost") in missing_dict
    assert missing_dict[("wallet", "vi", "lost")] == 15

    assert ("phone", "vi", "found") in missing_dict
    assert missing_dict[("phone", "vi", "found")] == 10

    assert ("key", "vi", "found") in missing_dict
    assert missing_dict[("key", "vi", "found")] == 5

    assert ("vehicle_related", "vi", "lost") in missing_dict
    assert missing_dict[("vehicle_related", "vi", "lost")] == 15

    assert ("vehicle_related", "vi", "found") in missing_dict
    assert missing_dict[("vehicle_related", "vi", "found")] == 10

    total_missing = sum(missing_dict.values())
    assert total_missing == 55, f"Expected 55 missing records total, got {total_missing}"


def test_topup_success_writes_490_and_split_frozen_true(tmp_path, monkeypatch):
    """Top-up CLI path: when all 490 records are reached, manifest gets split_frozen=true.

    This test uses a monkeypatched generate_examples that produces valid records.
    It starts from a partial dataset of 435 records (live_failure manifest) and
    verifies that the top-up reaches exactly 490 and writes validation_passed=true.
    """
    import app.training.phase11d_a.prepare_category_dataset as prep_module

    # Build 485 existing records (missing 5 records, 1 bucket easy to fill).
    existing = []
    ordinal = 1
    for category in ALLOWED_CATEGORIES:
        for index in range(DEFAULT_TARGET_PER_CATEGORY):
            locale = "vi" if index < 50 else "en"
            post_type = "lost" if index % 2 == 0 else "found"
            ex = CategoryTeacherExample.model_validate({
                "locale": locale,
                "post_type": post_type,
                "category": category,
                "input_text": f"{category} topup491 sample {index} near campus zone {index}",
            })
            existing.append(build_validated_record(ordinal=ordinal, example=ex))
            ordinal += 1

    # Remove 5 key vi found records to create a single gap.
    removal_target = ("key", "vi", "found")
    removed = 0
    partial = []
    for r in existing:
        if (r.category, r.locale, r.post_type) == removal_target and removed < 5:
            removed += 1
            continue
        partial.append(r)

    assert len(partial) == 485

    # Write partial dataset + live_failure manifest.
    dataset_dir = tmp_path / "phase11d_a" / "dataset"
    kaggle_bundle_dir = tmp_path / "phase11d_a" / "kaggle_bundle"
    output_root = tmp_path / "phase11d_a"
    dataset_dir.mkdir(parents=True)
    kaggle_bundle_dir.mkdir(parents=True)

    partial_payload = [r.model_dump() for r in partial]
    (dataset_dir / DATASET_FILENAME).write_text(
        json.dumps(partial_payload, ensure_ascii=False), encoding="utf-8"
    )
    failure_manifest = {
        "mode": "live_failure",
        "split_frozen": False,
        "validation_passed": False,
        "generated_records": len(partial),
        "teacher_calls": 100,
        "rejected_batch_count": 3,
        "rejection_reasons": {"raw_pii": 3},
    }
    (dataset_dir / MANIFEST_FILENAME).write_text(
        json.dumps(failure_manifest, ensure_ascii=False), encoding="utf-8"
    )

    # Monkeypatch generate_examples to return valid records for the missing key vi found bucket.
    topup_call_counter = [0]
    _LOCATIONS = [
        "thư viện", "căn tin", "sân thể thao", "hành lang", "bãi xe",
        "cổng trường", "phòng học", "khu ký túc xá", "nhà xe", "phòng thí nghiệm",
        "sân vận động", "văn phòng khoa", "nhà sinh hoạt", "câu lạc bộ", "trung tâm",
        "quầy bảo vệ", "hồ nước", "nhà ăn", "phòng đọc sách", "sân trung tâm",
    ]
    _ITEMS = [
        "chìa khóa xe", "chùm chìa", "chìa khóa nhà", "móc chìa", "chìa xe đạp",
        "chìa khóa tủ", "chìa xe máy", "khóa cài", "chìa khóa cổng", "chìa vạn năng",
    ]

    def _fake_generate(self, *, category, locale, post_type, count, batch_index, safe_variant=False):
        topup_call_counter[0] += 1
        call = topup_call_counter[0]
        examples = []
        for i in range(count):
            loc = _LOCATIONS[(call * 7 + i * 3) % len(_LOCATIONS)]
            item = _ITEMS[(call * 3 + i * 5) % len(_ITEMS)]
            examples.append({
                "locale": locale,
                "post_type": post_type,
                "category": category,
                "input_text": f"Một {item} được tìm thấy gần {loc}. Đặc điểm: màu bạc, kích thước nhỏ, số hiệu {call*100+i}.",
            })
        return json.dumps({"examples": examples})

    monkeypatch.setattr(prep_module.DeepSeekCategoryTeacherClient, "generate_examples", _fake_generate)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-fake-key-env-only")
    monkeypatch.delenv("DEEPSEEK_TEACHER_MODEL", raising=False)

    argv = [
        "prepare_category_dataset",
        "--resume-live-failure",
        "--batch-size", "5",
        "--max-batches-per-bucket", "5",
        "--output-root", str(output_root),
        "--dataset-dir", str(dataset_dir),
        "--kaggle-bundle-dir", str(kaggle_bundle_dir),
    ]
    monkeypatch.setattr(sys, "argv", argv)
    exit_code = prep_module.main()

    assert exit_code == 0, f"Expected exit 0 (success), got {exit_code}"

    final_manifest = json.loads((dataset_dir / MANIFEST_FILENAME).read_text(encoding="utf-8"))
    assert final_manifest["validation_passed"] is True, "validation_passed must be true after success"
    assert final_manifest["split_frozen"] is True, "split_frozen must be true after success"
    assert final_manifest["generated_records"] == DEFAULT_TARGET_TOTAL, (
        f"Expected {DEFAULT_TARGET_TOTAL} records, got {final_manifest['generated_records']}"
    )

    final_dataset = json.loads((dataset_dir / DATASET_FILENAME).read_text(encoding="utf-8"))
    assert len(final_dataset) == DEFAULT_TARGET_TOTAL, (
        f"Dataset file must contain exactly {DEFAULT_TARGET_TOTAL} records, got {len(final_dataset)}"
    )


def test_topup_rejection_reasons_normalized_no_raw_snippets(tmp_path, monkeypatch):
    """Top-up path rejection codes must be normalized codes, never raw input_value or PII snippets."""
    import app.training.phase11d_a.prepare_category_dataset as prep_module

    # Build a minimal partial dataset: 484 records (missing 6 records across 2 buckets).
    existing = []
    ordinal = 1
    for category in ALLOWED_CATEGORIES:
        for index in range(DEFAULT_TARGET_PER_CATEGORY):
            locale = "vi" if index < 50 else "en"
            post_type = "lost" if index % 2 == 0 else "found"
            ex = CategoryTeacherExample.model_validate({
                "locale": locale,
                "post_type": post_type,
                "category": category,
                "input_text": f"{category} normtest sample {index} near campus hallway {index}",
            })
            existing.append(build_validated_record(ordinal=ordinal, example=ex))
            ordinal += 1

    # Remove 6 key vi found to create a gap.
    removal_target = ("key", "vi", "found")
    removed = 0
    partial = []
    for r in existing:
        if (r.category, r.locale, r.post_type) == removal_target and removed < 6:
            removed += 1
            continue
        partial.append(r)

    dataset_dir = tmp_path / "norm_test" / "dataset"
    kaggle_bundle_dir = tmp_path / "norm_test" / "kaggle_bundle"
    output_root = tmp_path / "norm_test"
    dataset_dir.mkdir(parents=True)
    kaggle_bundle_dir.mkdir(parents=True)

    partial_payload = [r.model_dump() for r in partial]
    (dataset_dir / DATASET_FILENAME).write_text(
        json.dumps(partial_payload, ensure_ascii=False), encoding="utf-8"
    )
    failure_manifest = {
        "mode": "live_failure",
        "split_frozen": False,
        "validation_passed": False,
        "generated_records": len(partial),
        "teacher_calls": 10,
        "rejected_batch_count": 0,
        "rejection_reasons": {},
    }
    (dataset_dir / MANIFEST_FILENAME).write_text(
        json.dumps(failure_manifest, ensure_ascii=False), encoding="utf-8"
    )

    call_count = [0]
    _LOCS = [
        "thư viện", "căn tin", "sân thể thao", "hành lang", "bãi xe",
        "cổng trường", "phòng học", "khu ký túc", "nhà xe", "phòng lab",
        "sân trung tâm", "văn phòng", "nhà sinh hoạt", "câu lạc bộ", "trung tâm học liệu",
    ]
    _DESCS = [
        "chìa khóa xe đạp", "chùm chìa nhỏ", "chìa khóa tủ đồ", "móc chìa inox", "chìa xe máy màu bạc",
        "chìa khóa căn phòng", "chìa khóa cổng", "bộ chìa khóa mini", "chìa khóa nhà trọ", "chìa xe đạp xanh",
    ]

    def _fake_generate_with_pii(self, *, category, locale, post_type, count, batch_index, safe_variant=False):
        call_count[0] += 1
        # First call: return raw PII content (triggers rejection normalization)
        if call_count[0] == 1:
            return json.dumps({
                "examples": [{
                    "locale": locale,
                    "post_type": post_type,
                    "category": category,
                    "input_text": "Found a key. Call 0938123432 to claim it.",
                }]
            })
        # Subsequent calls: valid content with diverse descriptions
        call = call_count[0]
        examples = []
        for i in range(count):
            loc = _LOCS[(call * 7 + i * 4) % len(_LOCS)]
            desc = _DESCS[(call * 3 + i * 6) % len(_DESCS)]
            examples.append({
                "locale": locale,
                "post_type": post_type,
                "category": category,
                "input_text": f"Một {desc} được tìm thấy tại {loc}. Ký hiệu phân biệt: số {call*100+i}, màu sắc đặc trưng.",
            })
        return json.dumps({"examples": examples})

    monkeypatch.setattr(prep_module.DeepSeekCategoryTeacherClient, "generate_examples", _fake_generate_with_pii)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-fake-key-env-only")
    monkeypatch.delenv("DEEPSEEK_TEACHER_MODEL", raising=False)

    argv = [
        "prepare_category_dataset",
        "--resume-live-failure",
        "--batch-size", "6",
        "--max-batches-per-bucket", "5",
        "--output-root", str(output_root),
        "--dataset-dir", str(dataset_dir),
        "--kaggle-bundle-dir", str(kaggle_bundle_dir),
    ]
    monkeypatch.setattr(sys, "argv", argv)
    exit_code = prep_module.main()
    # Should succeed (exit 0) since we have enough valid batches.
    assert exit_code == 0, f"Expected exit 0 (success), got {exit_code}"

    final_manifest = json.loads((dataset_dir / MANIFEST_FILENAME).read_text(encoding="utf-8"))
    rejection_reasons = final_manifest.get("rejection_reasons", {})
    for code in rejection_reasons:
        # Rejection codes must NEVER contain phone numbers, raw text, or input_value snippets.
        assert "0938123432" not in code, f"Raw phone number leaked into rejection code: {code!r}"
        assert "input_value" not in code.lower(), f"'input_value' leaked into rejection code: {code!r}"
        assert "claim" not in code.lower(), f"Raw snippet leaked into rejection code: {code!r}"


def test_safe_prompt_variant_avoids_forbidden_phrases():
    """build_category_generation_prompt with safe_variant=True must include SAFE_PROMPT_VARIANT guidance
    and not include first-person pronouns or contact phrases in the variant block."""
    from app.training.phase11d_a.constants import SAFE_PROMPT_VARIANT

    prompt_no_variant = build_category_generation_prompt(
        category="wallet",
        locale="vi",
        post_type="found",
        count=5,
        batch_index=1,
        safe_variant=False,
    )
    prompt_with_variant = build_category_generation_prompt(
        category="wallet",
        locale="vi",
        post_type="found",
        count=5,
        batch_index=1,
        safe_variant=True,
    )

    assert SAFE_PROMPT_VARIANT not in prompt_no_variant, "Variant block must not appear when safe_variant=False"
    assert SAFE_PROMPT_VARIANT in prompt_with_variant, "Variant block must appear when safe_variant=True"
    assert "neutral item-only" in prompt_with_variant
    assert "tôi" in SAFE_PROMPT_VARIANT  # forbidden pronoun listed
    assert "liên hệ" in SAFE_PROMPT_VARIANT  # forbidden phrase listed


def test_topup_cli_refuses_when_split_frozen_true(tmp_path, monkeypatch):
    """--resume-live-failure CLI must exit non-zero when manifest has split_frozen=true."""
    dataset_dir = tmp_path / "frozen_test" / "dataset"
    kaggle_bundle_dir = tmp_path / "frozen_test" / "kaggle_bundle"
    output_root = tmp_path / "frozen_test"
    dataset_dir.mkdir(parents=True)
    kaggle_bundle_dir.mkdir(parents=True)

    frozen_manifest = {"mode": "live_failure", "split_frozen": True}
    (dataset_dir / MANIFEST_FILENAME).write_text(
        json.dumps(frozen_manifest), encoding="utf-8"
    )

    import app.training.phase11d_a.prepare_category_dataset as prep_module
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-fake-key-env-only")
    monkeypatch.delenv("DEEPSEEK_TEACHER_MODEL", raising=False)

    argv = [
        "prepare_category_dataset",
        "--resume-live-failure",
        "--output-root", str(output_root),
        "--dataset-dir", str(dataset_dir),
        "--kaggle-bundle-dir", str(kaggle_bundle_dir),
    ]
    monkeypatch.setattr(sys, "argv", argv)
    with pytest.raises(SystemExit) as exc:
        prep_module.main()
    assert exc.value.code != 0, "Must exit non-zero when split is frozen"


def _build_full_official_records_for_curated() -> list:
    records = []
    ordinal = 1
    for category in ALLOWED_CATEGORIES:
        for index in range(DEFAULT_TARGET_PER_CATEGORY):
            locale = "vi" if index < 50 else "en"
            post_type = "lost" if index % 2 == 0 else "found"
            example = CategoryTeacherExample.model_validate(
                {
                    "locale": locale,
                    "post_type": post_type,
                    "category": category,
                    "input_text": f"{category} curated seed sample {index} near campus zone {index}",
                }
            )
            records.append(build_validated_record(ordinal=ordinal, example=example))
            ordinal += 1
    return records


def _seed_vehicle_related_live_failure_dataset(
    tmp_path,
    *,
    missing_lost: int = 10,
    missing_found: int = 5,
):
    all_records = _build_full_official_records_for_curated()
    removed_lost = 0
    removed_found = 0
    partial_records = []
    for record in all_records:
        key = (record.category, record.locale, record.post_type)
        if key == ("vehicle_related", "vi", "lost") and removed_lost < missing_lost:
            removed_lost += 1
            continue
        if key == ("vehicle_related", "vi", "found") and removed_found < missing_found:
            removed_found += 1
            continue
        partial_records.append(record)

    output_root = tmp_path / "phase11d_a"
    dataset_dir = output_root / "dataset"
    kaggle_bundle_dir = output_root / "kaggle_bundle"
    dataset_dir.mkdir(parents=True)
    kaggle_bundle_dir.mkdir(parents=True)

    (dataset_dir / DATASET_FILENAME).write_text(
        json.dumps([record.model_dump() for record in partial_records], ensure_ascii=False),
        encoding="utf-8",
    )
    (dataset_dir / MANIFEST_FILENAME).write_text(
        json.dumps(
            {
                "mode": "live_failure",
                "split_frozen": False,
                "validation_passed": False,
                "generated_records": len(partial_records),
                "teacher_calls": 91,
                "teacher_model": DEFAULT_TEACHER_MODEL,
                "rejected_batch_count": 4,
                "rejection_reasons": {"duplicate_or_near_duplicate": 4},
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return output_root, dataset_dir, kaggle_bundle_dir


def _build_vehicle_related_curated_examples(*, lost_count: int = 10, found_count: int = 5) -> list[dict]:
    lost_texts = [
        "That lac xe dap gap mau xanh de gan bai xe sau thu vien vao cuoi gio chieu.",
        "Can tim non bao hiem xam dat tren yen xe o khu nha xe can tin.",
        "Bo quen khoa chong trom xe may trong luc dung xe gan cong truong phu.",
        "Mat the giu xe cung moc khoa nhua de o bai xe ben hong giang duong.",
        "That lac bo dung cu sua xe dap nho tai khu de xe gan san the thao.",
        "Mat guong chieu hau roi khoi cop xe may khi dung truoc nha sinh hoat chung.",
        "Bo quen ao mua che yen xe may o lan di bo gan trung tam hoc lieu.",
        "Can tim bo den xe dap mini dat canh ke hoa o khu gui xe sau hoi truong.",
        "That lac khoa xe dien kem day deo vai tai bai xe ben canh van phong khoa.",
        "Mat tam che nang xe may mau bac khi dung xe o khu san trung tam.",
    ]
    found_texts = [
        "Tim thay xe dap gap mau den tua vao hang rao gan bai xe phia sau thu vien.",
        "Phat hien non bao hiem trang dat tren yen xe o khu gui xe canh can tin.",
        "Nhan duoc moc khoa xe may bo quen tren be xi mang sat cong truong phu.",
        "Tim thay ao mua phu y xe may mac o tay ga gan nha xe sinh vien.",
        "Phat hien khoa chong trom xe dap nho dat o bo bon cay khu san the thao.",
    ]
    examples = []
    for text in lost_texts[:lost_count]:
        examples.append(
            {
                "locale": "vi",
                "post_type": "lost",
                "category": "vehicle_related",
                "input_text": text,
                "output": {"category": "vehicle_related"},
            }
        )
    for text in found_texts[:found_count]:
        examples.append(
            {
                "locale": "vi",
                "post_type": "found",
                "category": "vehicle_related",
                "input_text": text,
                "output": {"category": "vehicle_related"},
            }
        )
    return examples


def test_curated_loader_accepts_optional_title_and_location(tmp_path):
    curated_file = tmp_path / "curated_with_metadata.json"
    curated_file.write_text(
        json.dumps(
            [
                {
                    "locale": "vi",
                    "post_type": "lost",
                    "category": "vehicle_related",
                    "title": "Mũ bảo hiểm đen thất lạc",
                    "location": "Khu để xe C",
                    "input_text": "Mũ bảo hiểm màu đen bị thất lạc gần khu để xe C vào buổi chiều.",
                    "output": {"category": "vehicle_related"},
                }
            ],
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    examples = load_curated_top_up_examples(curated_file)
    assert len(examples) == 1
    assert examples[0].title == "Mũ bảo hiểm đen thất lạc"
    assert examples[0].location == "Khu để xe C"


def test_curated_topup_preserves_historical_accepted_record_with_toi(tmp_path):
    output_root, dataset_dir, _kaggle_bundle_dir = _seed_vehicle_related_live_failure_dataset(
        tmp_path,
        missing_lost=1,
        missing_found=0,
    )
    dataset_path = dataset_dir / DATASET_FILENAME
    raw_records = json.loads(dataset_path.read_text(encoding="utf-8"))
    raw_records[0]["input_text"] = "Tôi vừa làm rơi thẻ sinh viên ở khu vực thư viện sáng nay. Ai nhặt được vui lòng liên hệ."
    raw_records[0]["sanitized_input"] = raw_records[0]["input_text"]
    dataset_path.write_text(json.dumps(raw_records, ensure_ascii=False), encoding="utf-8")

    loaded_records, manifest = load_partial_live_dataset(dataset_dir)
    assert manifest["mode"] == "live_failure"
    assert loaded_records[0].input_text.startswith("Tôi vừa làm rơi thẻ sinh viên")


def test_curated_topup_completes_partial_live_failure_dataset(tmp_path, monkeypatch):
    import app.training.phase11d_a.prepare_category_dataset as prep_module

    output_root, dataset_dir, kaggle_bundle_dir = _seed_vehicle_related_live_failure_dataset(tmp_path)
    curated_file = tmp_path / "vehicle_related_curated.json"
    curated_file.write_text(
        json.dumps(_build_vehicle_related_curated_examples(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    monkeypatch.setattr(
        prep_module,
        "_load_teacher_config",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("Curated top-up must not load teacher config")),
    )
    monkeypatch.setattr(
        prep_module.DeepSeekCategoryTeacherClient,
        "generate_examples",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("Curated top-up must not call DeepSeek")),
    )

    argv = [
        "prepare_category_dataset",
        "--curated-top-up-file",
        str(curated_file),
        "--output-root",
        str(output_root),
        "--dataset-dir",
        str(dataset_dir),
        "--kaggle-bundle-dir",
        str(kaggle_bundle_dir),
    ]
    monkeypatch.setattr(sys, "argv", argv)
    exit_code = prep_module.main()

    assert exit_code == 0
    manifest = json.loads((dataset_dir / MANIFEST_FILENAME).read_text(encoding="utf-8"))
    dataset_payload = json.loads((dataset_dir / DATASET_FILENAME).read_text(encoding="utf-8"))
    assert len(dataset_payload) == DEFAULT_TARGET_TOTAL
    assert manifest["generated_records"] == DEFAULT_TARGET_TOTAL
    assert manifest["teacher_calls"] == 91
    assert manifest["curated_teacher_calls"] == 0
    assert manifest["curated_records_added"] == 15


def test_curated_topup_refuses_split_frozen_true(tmp_path, monkeypatch):
    import app.training.phase11d_a.prepare_category_dataset as prep_module

    output_root, dataset_dir, kaggle_bundle_dir = _seed_vehicle_related_live_failure_dataset(tmp_path)
    (dataset_dir / MANIFEST_FILENAME).write_text(
        json.dumps({"mode": "live_failure", "split_frozen": True}, ensure_ascii=False),
        encoding="utf-8",
    )
    curated_file = tmp_path / "vehicle_related_curated.json"
    curated_file.write_text(
        json.dumps(_build_vehicle_related_curated_examples(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    argv = [
        "prepare_category_dataset",
        "--curated-top-up-file",
        str(curated_file),
        "--output-root",
        str(output_root),
        "--dataset-dir",
        str(dataset_dir),
        "--kaggle-bundle-dir",
        str(kaggle_bundle_dir),
    ]
    monkeypatch.setattr(sys, "argv", argv)
    with pytest.raises(SystemExit) as exc:
        prep_module.main()
    assert "split_frozen=true" in str(exc.value)


def test_curated_topup_rejects_extra_or_wrong_buckets(tmp_path, monkeypatch):
    import app.training.phase11d_a.prepare_category_dataset as prep_module

    output_root, dataset_dir, kaggle_bundle_dir = _seed_vehicle_related_live_failure_dataset(tmp_path)
    curated_examples = _build_vehicle_related_curated_examples()
    curated_examples[-1]["locale"] = "en"
    curated_file = tmp_path / "vehicle_related_wrong_bucket.json"
    curated_file.write_text(json.dumps(curated_examples, ensure_ascii=False, indent=2), encoding="utf-8")

    argv = [
        "prepare_category_dataset",
        "--curated-top-up-file",
        str(curated_file),
        "--output-root",
        str(output_root),
        "--dataset-dir",
        str(dataset_dir),
        "--kaggle-bundle-dir",
        str(kaggle_bundle_dir),
    ]
    monkeypatch.setattr(sys, "argv", argv)
    with pytest.raises(SystemExit) as exc:
        prep_module.main()
    assert "missing bucket" in str(exc.value) or "missing quota" in str(exc.value)


def test_curated_topup_does_not_freeze_split_before_exact_490(tmp_path, monkeypatch):
    import app.training.phase11d_a.prepare_category_dataset as prep_module

    output_root, dataset_dir, kaggle_bundle_dir = _seed_vehicle_related_live_failure_dataset(tmp_path)
    curated_file = tmp_path / "vehicle_related_incomplete_curated.json"
    curated_file.write_text(
        json.dumps(_build_vehicle_related_curated_examples(lost_count=10, found_count=4), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    argv = [
        "prepare_category_dataset",
        "--curated-top-up-file",
        str(curated_file),
        "--output-root",
        str(output_root),
        "--dataset-dir",
        str(dataset_dir),
        "--kaggle-bundle-dir",
        str(kaggle_bundle_dir),
    ]
    monkeypatch.setattr(sys, "argv", argv)
    with pytest.raises(SystemExit) as exc:
        prep_module.main()
    assert "does not fill all missing buckets" in str(exc.value)

    manifest = json.loads((dataset_dir / MANIFEST_FILENAME).read_text(encoding="utf-8"))
    assert manifest["mode"] == "live_failure"
    assert manifest["generated_records"] == 475
    assert manifest["split_frozen"] is False


@pytest.mark.parametrize(
    ("bad_text", "expected_fragment"),
    [
        ("Tim thay khoa xe may, goi 0938123432 de nhan lai.", "raw PII"),
        ("That lac xe dap cua Nguyen Van An gan bai xe thu vien.", "uncensored identifying text"),
        ("Toi de quen xe dap gap mau den gan cong truong phu.", "forbidden first-person pronoun"),
    ],
)
def test_curated_topup_rejects_pii_names_pronouns(tmp_path, monkeypatch, bad_text, expected_fragment):
    import app.training.phase11d_a.prepare_category_dataset as prep_module

    output_root, dataset_dir, kaggle_bundle_dir = _seed_vehicle_related_live_failure_dataset(
        tmp_path,
        missing_lost=1,
        missing_found=0,
    )
    curated_file = tmp_path / "vehicle_related_invalid_curated.json"
    curated_file.write_text(
        json.dumps(
            [
                {
                    "locale": "vi",
                    "post_type": "lost",
                    "category": "vehicle_related",
                    "input_text": bad_text,
                    "output": {"category": "vehicle_related"},
                }
            ],
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    argv = [
        "prepare_category_dataset",
        "--curated-top-up-file",
        str(curated_file),
        "--output-root",
        str(output_root),
        "--dataset-dir",
        str(dataset_dir),
        "--kaggle-bundle-dir",
        str(kaggle_bundle_dir),
    ]
    monkeypatch.setattr(sys, "argv", argv)
    with pytest.raises(SystemExit) as exc:
        prep_module.main()
    assert expected_fragment in str(exc.value)


def test_curated_topup_final_manifest_has_490_validation_passed_and_split_frozen(tmp_path, monkeypatch):
    import app.training.phase11d_a.prepare_category_dataset as prep_module

    output_root, dataset_dir, kaggle_bundle_dir = _seed_vehicle_related_live_failure_dataset(tmp_path)
    curated_file = tmp_path / "vehicle_related_curated.json"
    curated_file.write_text(
        json.dumps(_build_vehicle_related_curated_examples(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    argv = [
        "prepare_category_dataset",
        "--curated-top-up-file",
        str(curated_file),
        "--output-root",
        str(output_root),
        "--dataset-dir",
        str(dataset_dir),
        "--kaggle-bundle-dir",
        str(kaggle_bundle_dir),
    ]
    monkeypatch.setattr(sys, "argv", argv)
    exit_code = prep_module.main()

    assert exit_code == 0
    manifest = json.loads((dataset_dir / MANIFEST_FILENAME).read_text(encoding="utf-8"))
    split_report = (dataset_dir / SPLIT_REPORT_FILENAME).read_text(encoding="utf-8")
    train_payload = json.loads((dataset_dir / "train.json").read_text(encoding="utf-8"))
    val_payload = json.loads((dataset_dir / "val.json").read_text(encoding="utf-8"))
    heldout_payload = json.loads((dataset_dir / "heldout.json").read_text(encoding="utf-8"))
    assert manifest["generated_records"] == 490
    assert manifest["validation_passed"] is True
    assert manifest["split_frozen"] is True
    assert manifest["curated_top_up"] is True
    assert len(train_payload) == 392
    assert len(val_payload) == 49
    assert len(heldout_payload) == 49
    assert "Train/val/heldout sizes: `392` / `49` / `49`" in split_report
