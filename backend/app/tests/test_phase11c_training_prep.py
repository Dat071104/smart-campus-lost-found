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


# Locate the phase11c package relative to its own import location rather than via
# `parents[N]` arithmetic. The repo layout (backend/app/...) and the container
# layout (/app/app/...) put the package at different depths, so a hard-coded
# `parents[3]` resolved to the wrong path in the container (that was the real cause
# of the container FileNotFoundError, not a "not packaged" issue — the assets ARE
# shipped). Deriving the path from the module makes these tests pass in both.
import app.training.phase11c as _phase11c_pkg

PHASE11C_DIR = Path(_phase11c_pkg.__file__).resolve().parent
REPO_ROOT = PHASE11C_DIR.parents[3]  # phase11c -> training -> app -> (backend|/app root)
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


# === Overwrite guard tests ===


def _make_input_file(dir_path: Path) -> Path:
    """Create a sample input JSONL and return its path."""
    path = dir_path / "input.jsonl"
    with path.open("w", encoding="utf-8") as f:
        for i in range(50):
            record = {
                "id": f"train_{i:06d}",
                "task": "rewrite_public_post",
                "input_text": f"Sample text {i}",
                "sanitized_input": f"Sanitized sample {i}",
                "target_json": {"rewritten_text": f"Rewritten sample {i}"},
                "safety_labels": {"contains_raw_pii": False, "contains_soft_pii": False},
                "category": "wallet",
                "locale": "en",
                "source": "synthetic",
                "teacher_model": "deepseek-v4-pro",
                "validation_status": "passed",
            }
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    return path


def _run_split(input_path: Path, output_dir: Path, overwrite: bool = False) -> int:
    from app.training.phase11c.split_train_eval import main as split_main
    import sys
    args = ["--input", str(input_path), "--output-dir", str(output_dir)]
    if overwrite:
        args.append("--overwrite")
    old_argv = sys.argv
    try:
        sys.argv = ["split_train_eval"] + args
        return split_main()
    except SystemExit as e:
        return e.code or 0
    finally:
        sys.argv = old_argv


def test_default_split_blocks_when_train_exists(tmp_path):
    """Default run blocks when train.jsonl already exists."""
    input_path = _make_input_file(tmp_path)
    out = tmp_path / "split_out"
    out.mkdir()
    (out / "train.jsonl").write_text('{"existing": true}\n', encoding="utf-8")
    exit_code = _run_split(input_path, out, overwrite=False)
    assert exit_code != 0, "Expected non-zero exit when train.jsonl exists"


def test_default_split_blocks_when_validation_exists(tmp_path):
    """Default run blocks when validation.jsonl already exists."""
    input_path = _make_input_file(tmp_path)
    out = tmp_path / "split_out"
    out.mkdir()
    (out / "validation.jsonl").write_text('{"existing": true}\n', encoding="utf-8")
    exit_code = _run_split(input_path, out, overwrite=False)
    assert exit_code != 0, "Expected non-zero exit when validation.jsonl exists"


def test_default_split_blocks_when_held_out_eval_exists(tmp_path):
    """Default run blocks when held_out_eval.jsonl already exists."""
    input_path = _make_input_file(tmp_path)
    out = tmp_path / "split_out"
    out.mkdir()
    (out / "held_out_eval.jsonl").write_text('{"existing": true}\n', encoding="utf-8")
    exit_code = _run_split(input_path, out, overwrite=False)
    assert exit_code != 0, "Expected non-zero exit when held_out_eval.jsonl exists"


def test_blocked_run_leaves_existing_content_unchanged(tmp_path):
    """Blocked run leaves existing file contents unchanged."""
    input_path = _make_input_file(tmp_path)
    out = tmp_path / "split_out"
    out.mkdir()
    existing_content = '{"original": true}\n'
    (out / "train.jsonl").write_text(existing_content, encoding="utf-8")
    _run_split(input_path, out, overwrite=False)
    assert (out / "train.jsonl").read_text(encoding="utf-8") == existing_content


def test_blocked_run_writes_no_partial_output(tmp_path):
    """Blocked run writes no partial output when overwrite is not set."""
    input_path = _make_input_file(tmp_path)
    out = tmp_path / "split_out"
    out.mkdir()
    existing_content = "existing\n"
    (out / "train.jsonl").write_text(existing_content, encoding="utf-8")
    before = {p.name: p.read_text(encoding="utf-8") for p in out.glob("*.jsonl")}
    exit_code = _run_split(input_path, out, overwrite=False)
    after = {p.name: p.read_text(encoding="utf-8") for p in out.glob("*.jsonl")}
    assert exit_code != 0, "Expected blocked split run to fail"
    assert before == after, "Blocked run should not create or modify split output files"
    assert not (out / "validation.jsonl").exists(), "validation.jsonl should not be written on blocked run"
    assert not (out / "held_out_eval.jsonl").exists(), "held_out_eval.jsonl should not be written on blocked run"
    assert (out / "train.jsonl").read_text(encoding="utf-8") == existing_content


def test_overwrite_allows_replacement(tmp_path):
    """--overwrite allows replacement of existing files."""
    input_path = _make_input_file(tmp_path)
    out = tmp_path / "split_out"
    out.mkdir(parents=True, exist_ok=True)
    old_content = '{"old": true}\n'
    (out / "train.jsonl").write_text(old_content, encoding="utf-8")
    (out / "validation.jsonl").write_text(old_content, encoding="utf-8")
    (out / "held_out_eval.jsonl").write_text(old_content, encoding="utf-8")
    exit_code = _run_split(input_path, out, overwrite=True)
    assert exit_code == 0, f"split_main returned {exit_code}"
    for name in ("train.jsonl", "validation.jsonl", "held_out_eval.jsonl"):
        content = (out / name).read_text(encoding="utf-8")
        assert content.strip() != "", f"{name} is empty after --overwrite"
        assert '"old"' not in content, f"{name} still contains old content"


def test_successful_split_creates_all_three_files(tmp_path):
    """Successful split creates all three output files."""
    input_path = _make_input_file(tmp_path)
    out = tmp_path / "split_out"
    exit_code = _run_split(input_path, out, overwrite=False)
    assert exit_code == 0, f"split_main returned {exit_code}"
    for name in ("train.jsonl", "validation.jsonl", "held_out_eval.jsonl"):
        assert (out / name).exists(), f"{name} not created"
        assert (out / name).stat().st_size > 0, f"{name} is empty"


def test_split_no_id_overlap_after_overwrite(tmp_path):
    """No ID overlap still passes with --overwrite."""
    input_path = _make_input_file(tmp_path)
    out = tmp_path / "split_out"
    _run_split(input_path, out, overwrite=False)
    _run_split(input_path, out, overwrite=True)
    partitions = {}
    for name in ("train", "validation", "held_out_eval"):
        content = (out / f"{name}.jsonl").read_text(encoding="utf-8")
        records = [json.loads(line) for line in content.strip().splitlines() if line]
        partitions[name] = {r["id"] for r in records}
    assert partitions["train"].isdisjoint(partitions["validation"])
    assert partitions["train"].isdisjoint(partitions["held_out_eval"])
    assert partitions["validation"].isdisjoint(partitions["held_out_eval"])


def test_split_fingerprint_bucket_no_overlap_after_overwrite(tmp_path):
    """No fingerprint bucket overlap still passes with --overwrite."""
    from app.training.phase11c.split_train_eval import make_group_key
    input_path = _make_input_file(tmp_path)
    out = tmp_path / "split_out"
    _run_split(input_path, out, overwrite=False)
    _run_split(input_path, out, overwrite=True)
    partitions = {}
    for name in ("train", "validation", "held_out_eval"):
        content = (out / f"{name}.jsonl").read_text(encoding="utf-8")
        records = [json.loads(line) for line in content.strip().splitlines() if line]
        partitions[name] = {make_group_key(r) for r in records}
    assert partitions["train"].isdisjoint(partitions["validation"]), "Train and validation share fingerprint buckets"
    assert partitions["train"].isdisjoint(partitions["held_out_eval"]), "Train and held_out_eval share fingerprint buckets"
    assert partitions["validation"].isdisjoint(partitions["held_out_eval"]), "Validation and held_out_eval share fingerprint buckets"
