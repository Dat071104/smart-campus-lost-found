import json
from pathlib import Path

import pytest

from app.training.phase11c.schemas import TrainingSample
from app.training.phase11c.split_train_eval import make_group_key, split_records
from app.training.phase11c.teacher_client import (
    TeacherClientConfig,
    TeacherValidationError,
    parse_teacher_response,
)


REPO_ROOT = Path(__file__).resolve().parents[3]
PHASE11C_DIR = REPO_ROOT / "backend" / "app" / "training" / "phase11c"
CONFIG_DIR = PHASE11C_DIR / "configs"
NOTEBOOK_DIR = PHASE11C_DIR / "notebooks"


def test_training_sample_schema_accepts_valid_record():
    sample = TrainingSample.model_validate(
        {
            "id": "train_000001",
            "task": "rewrite_public_post",
            "input_text": "Nhặt được thẻ sinh viên gần thư viện, vui lòng mô tả đặc điểm để nhận.",
            "sanitized_input": "Nhặt được thẻ sinh viên gần thư viện, vui lòng mô tả đặc điểm để nhận.",
            "target_json": {"rewritten_text": "Nhặt được thẻ sinh viên gần thư viện, vui lòng mô tả đặc điểm để nhận."},
            "safety_labels": {"contains_raw_pii": False, "contains_soft_pii": False},
            "category": "student_card",
            "locale": "vi",
            "source": "synthetic",
            "teacher_model": "deepseek-v4-pro",
            "validation_status": "passed",
        }
    )
    assert sample.id == "train_000001"


def test_missing_deepseek_api_key_fails_safely(monkeypatch):
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    config = TeacherClientConfig.from_env()
    with pytest.raises(SystemExit) as exc:
        config.ensure_ready_or_exit()
    assert "DEEPSEEK_API_KEY" in str(exc.value)
    assert "set-in-shell-only" in str(exc.value)


@pytest.mark.parametrize(
    ("task", "raw_content"),
    [
        ("rewrite_public_post", '{"rewritten_text":"Liên hệ 0938123432 để nhận lại"}'),
        ("rewrite_public_post", '{"rewritten_text":"Email nguyenvana@student.edu.vn để nhận"}'),
        ("rewrite_public_post", '{"rewritten_text":"MSSV 2251120345 đang ở quầy"}'),
        ("rewrite_public_post", '{"rewritten_text":"CCCD 079203004525 đã được tìm thấy"}'),
        ("rewrite_public_post", '{"rewritten_text":"Biển số 59A1-12345 đang ở cổng"}'),
        ("rewrite_public_post", '{"rewritten_text":"Đồ của Nguyễn Văn An đang ở bàn trực"}'),
    ],
)
def test_teacher_output_validator_rejects_raw_identifiers(task, raw_content):
    with pytest.raises(TeacherValidationError):
        parse_teacher_response(task=task, raw_content=raw_content)


def test_teacher_output_validator_rejects_invalid_category():
    with pytest.raises(TeacherValidationError):
        parse_teacher_response(task="suggest_category", raw_content='{"category":"invalid_category"}')


def test_split_script_produces_no_overlap():
    records = [
        {
            "id": f"train_{index:06d}",
            "task": "rewrite_public_post",
            "input_text": f"Lost wallet sample {index}",
            "sanitized_input": f"Lost wallet sample {index}",
            "target_json": {"rewritten_text": f"Lost wallet sample {index}"},
            "safety_labels": {"contains_raw_pii": False, "contains_soft_pii": False},
            "category": "wallet",
            "locale": "en",
            "source": "synthetic",
            "teacher_model": "deepseek-v4-pro",
            "validation_status": "passed",
        }
        for index in range(30)
    ]
    partitions = split_records(records, seed=11)
    bucket_ids = {name: {record["id"] for record in bucket} for name, bucket in partitions.items()}
    assert bucket_ids["train"].isdisjoint(bucket_ids["validation"])
    assert bucket_ids["train"].isdisjoint(bucket_ids["held_out_eval"])
    assert bucket_ids["validation"].isdisjoint(bucket_ids["held_out_eval"])


def test_split_groups_keep_near_duplicates_together():
    base = {
        "task": "rewrite_public_post",
        "target_json": {"rewritten_text": "Found a phone near gate A."},
        "safety_labels": {"contains_raw_pii": False, "contains_soft_pii": False},
        "category": "phone",
        "locale": "en",
        "source": "synthetic",
        "teacher_model": "deepseek-v4-pro",
        "validation_status": "passed",
    }
    record_one = {
        **base,
        "id": "train_000001",
        "input_text": "Found a phone near gate A.",
        "sanitized_input": "Found a phone near gate A.",
    }
    record_two = {
        **base,
        "id": "train_000002",
        "input_text": "Found a phone near gate A!!",
        "sanitized_input": "Found a phone near gate A!!",
    }
    assert make_group_key(record_one) == make_group_key(record_two)
    partitions = split_records([record_one, record_two], seed=11)
    bucket_sizes = [len(bucket) for bucket in partitions.values() if bucket]
    assert bucket_sizes == [2]


def test_config_templates_have_required_keys_and_safe_output_dir():
    required = {
        "model_name_or_path",
        "stage",
        "finetuning_type",
        "quantization_bit",
        "dataset",
        "template",
        "cutoff_len",
        "learning_rate",
        "num_train_epochs",
        "lora_rank",
        "lora_alpha",
        "lora_dropout",
        "output_dir",
        "save_strategy",
        "eval_strategy",
    }
    for path in CONFIG_DIR.glob("*.yaml"):
        content = path.read_text(encoding="utf-8")
        parsed = {}
        for line in content.splitlines():
            line = line.strip()
            if not line or line.startswith("#") or ":" not in line:
                continue
            key, value = line.split(":", 1)
            parsed[key.strip()] = value.strip()
        missing = required - parsed.keys()
        assert not missing, f"{path.name} missing {missing}"
        output_dir = parsed["output_dir"]
        assert "REPLACE_WITH_OUTPUT_DIR_OUTSIDE_REPO" in output_dir or str(REPO_ROOT) not in output_dir


def test_trl_template_output_dir_is_placeholder():
    content = (CONFIG_DIR / "trl_sft_qwen25_qlora_template.py").read_text(encoding="utf-8")
    assert "REPLACE_WITH_OUTPUT_DIR_OUTSIDE_REPO" in content
    assert "RUN_TRAINING" in content


def test_notebook_templates_are_valid_json():
    for path in NOTEBOOK_DIR.glob("*.ipynb"):
        payload = json.loads(path.read_text(encoding="utf-8"))
        assert payload["nbformat"] == 4
        assert payload["cells"]


def test_no_model_artifacts_in_training_directory():
    forbidden_suffixes = {".gguf", ".safetensors", ".bin", ".pt", ".pth"}
    forbidden_names = {"adapter_model", "checkpoint"}
    for path in PHASE11C_DIR.rglob("*"):
        if not path.is_file():
            continue
        assert path.suffix not in forbidden_suffixes, f"Unexpected model artifact: {path}"
        assert all(token not in path.name.lower() for token in forbidden_names), f"Unexpected artifact-like file: {path}"
