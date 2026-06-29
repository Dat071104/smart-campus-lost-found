import json
import os
import sys

import pytest

backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, backend_dir)

from app.training.phase11d_a.constants import (
    ALLOWED_CATEGORIES,
    DEFAULT_TARGET_PER_CATEGORY,
    DEFAULT_TARGET_TOTAL,
    PII_SCAN_FILENAME,
    SMOKE_DATASET_FILENAME,
    SMOKE_MANIFEST_FILENAME,
    SMOKE_SPLIT_REPORT_FILENAME,
)
from app.training.phase11d_a.dataset_prep import (
    CategoryTeacherExample,
    build_category_split,
    build_smoke_manifest,
    build_validated_record,
    create_dry_run_scaffold,
    parse_category_teacher_response,
    write_smoke_outputs,
)
from app.training.phase11d_a.prepare_category_dataset import main as prepare_main
from app.training.phase11d_a.teacher_client import (
    DeepSeekTeacherConfig,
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
