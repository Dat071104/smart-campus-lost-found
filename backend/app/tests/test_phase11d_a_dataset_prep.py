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
)
from app.training.phase11d_a.dataset_prep import (
    CategoryTeacherExample,
    build_category_split,
    build_validated_record,
    create_dry_run_scaffold,
    parse_category_teacher_response,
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
