from __future__ import annotations

import hashlib
import json
import re
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.services.sanitizer import LOWERCASE_FULL_NAME_PATTERN, contains_raw_pii, sanitize_text
from app.training.phase11d_a.constants import (
    ALLOWED_CATEGORIES,
    ALLOWED_LOCALES,
    ALLOWED_POST_TYPES,
    ALLOWED_TASK,
    DATASET_FILENAME,
    DATASET_INFO_FILENAME,
    DEFAULT_SPLIT_SEED,
    DEFAULT_TARGET_PER_CATEGORY,
    DEFAULT_TARGET_TOTAL,
    DEFAULT_TEACHER_MODEL,
    DEFAULT_VI_COUNT_PER_CATEGORY,
    HELDOUT_FILENAME,
    KAGGLE_METADATA_TEMPLATE_FILENAME,
    LLAMAFACTORY_DATASET_NAME,
    LLAMAFACTORY_HELDOUT_NAME,
    LLAMAFACTORY_VAL_NAME,
    MANIFEST_FILENAME,
    PII_SCAN_FILENAME,
    PROMPT_VERSION,
    SMOKE_DATASET_FILENAME,
    SMOKE_MANIFEST_FILENAME,
    SMOKE_OUTPUT_DIR_NAME,
    SMOKE_SPLIT_REPORT_FILENAME,
    SPLIT_REPORT_FILENAME,
    TRAIN_FILENAME,
    VAL_FILENAME,
)
from app.training.phase11d_a.teacher_client import TeacherValidationError

# Rejection codes — safe normalized strings that never contain raw teacher text,
# PII, or input_value snippets. Used in both smoke and official manifests.
REJECTION_CODE_RAW_PII = "raw_pii"
REJECTION_CODE_UNCENSORED = "uncensored_identifying_text"
REJECTION_CODE_INVALID_JSON = "invalid_json"
REJECTION_CODE_UNKNOWN_CATEGORY = "unknown_category"
REJECTION_CODE_DUPLICATE = "duplicate_or_near_duplicate"
REJECTION_CODE_SCHEMA = "schema_validation_error"


def normalize_teacher_validation_error(exc: TeacherValidationError) -> str:
    """Map a TeacherValidationError message to a safe normalized rejection code.

    Never leaks raw teacher text, PII, phone numbers, names, emails, or
    long traceback fragments into logs or manifests.
    """
    msg = str(exc)
    if "raw PII" in msg:
        return REJECTION_CODE_RAW_PII
    if "uncensored identifying text" in msg or "likely full name" in msg:
        return REJECTION_CODE_UNCENSORED
    if "not valid JSON" in msg or "must be a JSON object" in msg:
        return REJECTION_CODE_INVALID_JSON
    if "category mismatch" in msg:
        return REJECTION_CODE_UNKNOWN_CATEGORY
    # locale mismatch, post_type mismatch, or any batch-level schema error
    if "mismatch" in msg:
        return REJECTION_CODE_SCHEMA
    if "duplicate" in msg.lower():
        return REJECTION_CODE_DUPLICATE
    # Catch-all for Pydantic validation errors that did not match above
    return REJECTION_CODE_SCHEMA


UPPER_VI = "A-ZÃ€ÃÃ‚ÃƒÃˆÃ‰ÃŠÃŒÃÃ’Ã“Ã”Ã•Ã™ÃšÄ‚ÄÄ¨Å¨Æ Æ¯áº áº¢áº¤áº¦áº¨áºªáº¬áº®áº°áº²áº´áº¶áº¸áººáº¼áº¾á»€á»‚á»„á»†á»ˆá»Šá»Œá»Žá»á»’á»”á»–á»˜á»šá»œá»žá» á»¢á»¤á»¦á»¨á»ªá»¬á»®á»°á»²Ãá»¶á»¸"
LOWER_VI = "a-zÃ Ã¡Ã¢Ã£Ã¨Ã©ÃªÃ¬Ã­Ã²Ã³Ã´ÃµÃ¹ÃºÄƒÄ‘Ä©Å©Æ¡Æ°áº¡áº£áº¥áº§áº©áº«áº­áº¯áº±áº³áºµáº·áº¹áº»áº½áº¿á»á»ƒá»…á»‡á»‰á»‹á»á»á»‘á»“á»•á»—á»™á»›á»á»Ÿá»¡á»£á»¥á»§á»©á»«á»­á»¯á»±á»³Ã½á»·á»¹"
TITLECASE_VI_FULL_NAME_PATTERN = re.compile(
    rf"\b(?:Nguyen|Nguyá»…n|Tran|Tráº§n|Le|LÃª|Pham|Pháº¡m|Phan|Huynh|Huá»³nh|Hoang|HoÃ ng|Vu|VÅ©|Vo|VÃµ|Dang|Äáº·ng|Bui|BÃ¹i|Do|Äá»—|Ho|Há»“|Ngo|NgÃ´|Duong|DÆ°Æ¡ng|Ly|LÃ½)"
    rf"(?:\s+[{UPPER_VI}][{LOWER_VI}]+){{1,3}}\b"
)
ENGLISH_FULL_NAME_PATTERN = re.compile(r"\b[A-Z][a-z]{2,}(?:\s+[A-Z][a-z]{2,}){1,2}\b")
ENGLISH_NAME_STOPWORDS = {
    "Lost Wallet",
    "Found Wallet",
    "Student Card",
    "Lost Phone",
    "Found Phone",
    "Lost Key",
    "Found Key",
    "Campus Library",
}
FORBIDDEN_FIRST_PERSON_PATTERNS = (
    re.compile(r"\b(?:i|me|my|mine)\b", re.IGNORECASE),
    re.compile(r"\b(?:toi|minh)\b", re.IGNORECASE),
    re.compile(r"\b(?:tôi|mình)\b", re.IGNORECASE),
)


def _validate_synthetic_input_text(value: str, *, reject_first_person_pronouns: bool = True) -> str:
    stripped = " ".join(value.split()).strip()
    if not stripped:
        raise ValueError("input_text must not be empty")
    if contains_raw_pii(stripped):
        raise ValueError("input_text contains raw PII")
    if sanitize_text(stripped) != stripped:
        raise ValueError("input_text contains uncensored identifying text")
    if _contains_disallowed_full_name(stripped):
        raise ValueError("input_text contains a likely full name")
    if reject_first_person_pronouns and _contains_forbidden_first_person_pronoun(stripped):
        raise ValueError("input_text contains a forbidden first-person pronoun")
    return stripped


class CategoryTeacherExample(BaseModel):
    model_config = ConfigDict(extra="forbid")

    locale: str
    post_type: str
    category: str
    input_text: str = Field(min_length=12, max_length=500)

    @field_validator("locale")
    @classmethod
    def validate_locale(cls, value: str) -> str:
        if value not in ALLOWED_LOCALES:
            raise ValueError(f"Unsupported locale: {value}")
        return value

    @field_validator("post_type")
    @classmethod
    def validate_post_type(cls, value: str) -> str:
        if value not in ALLOWED_POST_TYPES:
            raise ValueError(f"Unsupported post_type: {value}")
        return value

    @field_validator("category")
    @classmethod
    def validate_category(cls, value: str) -> str:
        if value not in ALLOWED_CATEGORIES:
            raise ValueError(f"Unsupported category: {value}")
        return value

    @field_validator("input_text")
    @classmethod
    def validate_input_text(cls, value: str) -> str:
        return _validate_synthetic_input_text(value)


class TeacherBatchResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    examples: list[CategoryTeacherExample] = Field(min_length=1, max_length=20)


class CuratedTopUpExample(BaseModel):
    model_config = ConfigDict(extra="forbid")

    locale: str
    post_type: str
    category: str
    input_text: str = Field(min_length=12, max_length=500)
    title: str | None = None
    location: str | None = None
    output: dict[str, str]

    @field_validator("locale")
    @classmethod
    def validate_locale(cls, value: str) -> str:
        if value not in ALLOWED_LOCALES:
            raise ValueError(f"Unsupported locale: {value}")
        return value

    @field_validator("post_type")
    @classmethod
    def validate_post_type(cls, value: str) -> str:
        if value not in ALLOWED_POST_TYPES:
            raise ValueError(f"Unsupported post_type: {value}")
        return value

    @field_validator("category")
    @classmethod
    def validate_category(cls, value: str) -> str:
        if value not in ALLOWED_CATEGORIES:
            raise ValueError(f"Unsupported category: {value}")
        return value

    @field_validator("input_text")
    @classmethod
    def validate_input_text(cls, value: str) -> str:
        return _validate_synthetic_input_text(value)

    @model_validator(mode="after")
    def validate_output(self) -> "CuratedTopUpExample":
        CategoryTeacherExample.model_validate(
            {
                "locale": self.locale,
                "post_type": self.post_type,
                "category": self.category,
                "input_text": self.input_text,
            }
        )
        if self.output != {"category": self.category}:
            raise ValueError(f'output must equal {{"category":"{self.category}"}} exactly')
        return self


class CategoryDatasetRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, max_length=128)
    task: str
    locale: str
    post_type: str
    category: str
    input_text: str = Field(min_length=12, max_length=500)
    sanitized_input: str = Field(min_length=12, max_length=500)
    target_json: dict[str, Any]
    source: str
    teacher_model: str = Field(min_length=1, max_length=128)
    prompt_version: str = Field(min_length=1, max_length=128)
    validation_status: str
    notes: str

    @field_validator("task")
    @classmethod
    def validate_task(cls, value: str) -> str:
        if value != ALLOWED_TASK:
            raise ValueError(f"Unsupported task: {value}")
        return value

    @field_validator("locale")
    @classmethod
    def validate_locale(cls, value: str) -> str:
        if value not in ALLOWED_LOCALES:
            raise ValueError(f"Unsupported locale: {value}")
        return value

    @field_validator("post_type")
    @classmethod
    def validate_post_type(cls, value: str) -> str:
        if value not in ALLOWED_POST_TYPES:
            raise ValueError(f"Unsupported post_type: {value}")
        return value

    @field_validator("category")
    @classmethod
    def validate_category(cls, value: str) -> str:
        if value not in ALLOWED_CATEGORIES:
            raise ValueError(f"Unsupported category: {value}")
        return value

    @field_validator("source")
    @classmethod
    def validate_source(cls, value: str) -> str:
        if value != "synthetic":
            raise ValueError("source must be synthetic")
        return value

    @field_validator("validation_status")
    @classmethod
    def validate_status(cls, value: str) -> str:
        if value != "passed":
            raise ValueError("validation_status must be passed")
        return value

    @field_validator("notes")
    @classmethod
    def validate_notes(cls, value: str) -> str:
        if value != "synthetic":
            raise ValueError("notes must be synthetic")
        return value

    @field_validator("prompt_version")
    @classmethod
    def validate_prompt_version(cls, value: str) -> str:
        if value != PROMPT_VERSION:
            raise ValueError(f"Unsupported prompt_version: {value}")
        return value

    @model_validator(mode="after")
    def validate_record(self) -> "CategoryDatasetRecord":
        _validate_synthetic_input_text(self.input_text, reject_first_person_pronouns=False)
        expected_sanitized = sanitize_text(self.input_text)
        if expected_sanitized != self.sanitized_input:
            raise ValueError("sanitized_input must match sanitize_text(input_text)")
        if contains_raw_pii(self.input_text) or contains_raw_pii(self.sanitized_input):
            raise ValueError("record contains raw PII")
        if _contains_disallowed_full_name(self.input_text):
            raise ValueError("record contains a likely full name")

        category = self.target_json.get("category")
        if category != self.category:
            raise ValueError("target_json.category must match category")
        if category not in ALLOWED_CATEGORIES:
            raise ValueError(f"Unsupported target_json.category: {category}")
        return self


class SplitTargets(BaseModel):
    train: int
    val: int
    heldout: int


def parse_category_teacher_response(
    *,
    raw_content: str,
    expected_category: str,
    expected_locale: str,
    expected_post_type: str,
) -> list[CategoryTeacherExample]:
    try:
        payload = json.loads(raw_content)
    except json.JSONDecodeError as exc:
        raise TeacherValidationError("Teacher response is not valid JSON.") from exc

    if not isinstance(payload, dict):
        raise TeacherValidationError("Teacher response must be a JSON object.")

    try:
        batch = TeacherBatchResponse.model_validate(payload)
    except Exception as exc:
        raise TeacherValidationError(str(exc)) from exc

    normalized_seen: set[str] = set()
    for example in batch.examples:
        if example.category != expected_category:
            raise TeacherValidationError(
                f"Teacher response category mismatch: expected {expected_category}, got {example.category}"
            )
        if example.locale != expected_locale:
            raise TeacherValidationError(
                f"Teacher response locale mismatch: expected {expected_locale}, got {example.locale}"
            )
        if example.post_type != expected_post_type:
            raise TeacherValidationError(
                f"Teacher response post_type mismatch: expected {expected_post_type}, got {example.post_type}"
            )

        normalized = normalize_example_text(example.input_text)
        if normalized in normalized_seen:
            raise TeacherValidationError("Teacher response contains duplicate examples within the same batch.")
        normalized_seen.add(normalized)
    return batch.examples


def build_validated_record(
    *,
    ordinal: int,
    example: CategoryTeacherExample,
    teacher_model: str = DEFAULT_TEACHER_MODEL,
) -> CategoryDatasetRecord:
    return CategoryDatasetRecord.model_validate(
        {
            "id": f"phase11d_a_cat_{ordinal:04d}",
            "task": ALLOWED_TASK,
            "locale": example.locale,
            "post_type": example.post_type,
            "category": example.category,
            "input_text": example.input_text,
            "sanitized_input": sanitize_text(example.input_text),
            "target_json": {"category": example.category},
            "source": "synthetic",
            "teacher_model": teacher_model,
            "prompt_version": PROMPT_VERSION,
            "validation_status": "passed",
            "notes": "synthetic",
        }
    )


def normalize_example_text(text: str) -> str:
    normalized = sanitize_text(text) or ""
    normalized = normalized.casefold()
    normalized = re.sub(r"\s+", " ", normalized).strip()
    normalized = re.sub(r"[^0-9a-zàáâãèéêìíòóôõùúăđĩũơưạảấầẩẫậắằẳẵặẹẻẽếềểễệỉịọỏốồổỗộớờởỡợụủứừửữựỳýỷỹỵ ]", "", normalized)
    return normalized


def build_group_key(record: CategoryDatasetRecord) -> str:
    normalized = normalize_example_text(record.input_text)
    return hashlib.sha256(f"{record.category}|{normalized}".encode("utf-8")).hexdigest()


def is_near_duplicate(candidate: str, existing_normalized: set[str]) -> bool:
    normalized = normalize_example_text(candidate)
    if normalized in existing_normalized:
        return True

    candidate_tokens = set(normalized.split())
    for existing in existing_normalized:
        ratio = SequenceMatcher(None, normalized, existing).ratio()
        if ratio >= 0.94:
            return True
        existing_tokens = set(existing.split())
        if candidate_tokens and existing_tokens:
            overlap = len(candidate_tokens & existing_tokens) / max(len(candidate_tokens | existing_tokens), 1)
            if overlap >= 0.9:
                return True
    return False


def build_category_split(
    records: list[CategoryDatasetRecord],
    *,
    seed: int = DEFAULT_SPLIT_SEED,
) -> dict[str, list[dict[str, Any]]]:
    import random

    by_category: dict[str, list[CategoryDatasetRecord]] = defaultdict(list)
    for record in records:
        by_category[record.category].append(record)

    partitions: dict[str, list[dict[str, Any]]] = {"train": [], "val": [], "heldout": []}
    for category in ALLOWED_CATEGORIES:
        category_records = by_category.get(category, [])
        targets = _split_targets_for_category(len(category_records))
        groups: dict[str, list[CategoryDatasetRecord]] = defaultdict(list)
        for record in category_records:
            groups[build_group_key(record)].append(record)

        group_keys = sorted(groups)
        random.Random(f"{seed}:{category}").shuffle(group_keys)

        counts = {"train": 0, "val": 0, "heldout": 0}
        max_counts = {"train": targets.train, "val": targets.val, "heldout": targets.heldout}
        for key in group_keys:
            bucket = _pick_bucket_for_group(group_size=len(groups[key]), counts=counts, max_counts=max_counts)
            counts[bucket] += len(groups[key])
            partitions[bucket].extend(record.model_dump() for record in groups[key])

    return partitions


def build_dataset_info() -> dict[str, Any]:
    return {
        LLAMAFACTORY_DATASET_NAME: {
            "file_name": TRAIN_FILENAME,
            "formatting": "alpaca",
            "columns": {
                "prompt": "instruction",
                "query": "input",
                "response": "output",
            },
        },
        LLAMAFACTORY_VAL_NAME: {
            "file_name": VAL_FILENAME,
            "formatting": "alpaca",
            "columns": {
                "prompt": "instruction",
                "query": "input",
                "response": "output",
            },
        },
        LLAMAFACTORY_HELDOUT_NAME: {
            "file_name": HELDOUT_FILENAME,
            "formatting": "alpaca",
            "columns": {
                "prompt": "instruction",
                "query": "input",
                "response": "output",
            },
        },
    }


def build_dataset_manifest(
    *,
    mode: str,
    output_root: Path,
    dataset_dir: Path,
    kaggle_bundle_dir: Path,
    split_seed: int,
    generated_records: int,
    target_total: int = DEFAULT_TARGET_TOTAL,
    teacher_calls: int = 0,
    split_frozen: bool = False,
    validation_passed: bool = False,
    teacher_model: str = DEFAULT_TEACHER_MODEL,
) -> dict[str, Any]:
    return {
        "phase": "11D-A",
        "task": ALLOWED_TASK,
        "mode": mode,
        "teacher_approved": mode == "live",
        "teacher_model": teacher_model,
        "prompt_version": PROMPT_VERSION,
        "base_model": "Qwen/Qwen2.5-7B-Instruct",
        "target_total": target_total,
        "generated_records": generated_records,
        "target_per_category": DEFAULT_TARGET_PER_CATEGORY,
        "target_distribution": _build_target_distribution(),
        "split_seed": split_seed,
        "split_ratios": {"train": 0.8, "val": 0.1, "heldout": 0.1},
        "teacher_calls": teacher_calls,
        "validation_passed": validation_passed,
        "split_frozen": split_frozen,
        "output_root": str(output_root),
        "dataset_dir": str(dataset_dir),
        "kaggle_bundle_dir": str(kaggle_bundle_dir),
        "artifacts": {
            "validated_dataset": str(dataset_dir / DATASET_FILENAME),
            "train": str(dataset_dir / TRAIN_FILENAME),
            "val": str(dataset_dir / VAL_FILENAME),
            "heldout": str(dataset_dir / HELDOUT_FILENAME),
            "manifest": str(dataset_dir / MANIFEST_FILENAME),
            "pii_scan_report": str(dataset_dir / PII_SCAN_FILENAME),
            "split_report": str(dataset_dir / SPLIT_REPORT_FILENAME),
            "dataset_info": str(dataset_dir / DATASET_INFO_FILENAME),
            "kaggle_metadata_template": str(kaggle_bundle_dir / KAGGLE_METADATA_TEMPLATE_FILENAME),
        },
    }


def build_pii_scan_report(records: list[CategoryDatasetRecord], *, mode: str) -> dict[str, Any]:
    issues: list[dict[str, Any]] = []
    for record in records:
        text = record.input_text
        sanitized = record.sanitized_input
        if contains_raw_pii(text) or contains_raw_pii(sanitized) or sanitize_text(text) != text:
            issues.append({"id": record.id, "reason": "pii_or_uncensored_identifier"})

    return {
        "phase": "11D-A",
        "task": ALLOWED_TASK,
        "mode": mode,
        "records_scanned": len(records),
        "issues_found": len(issues),
        "passed": not issues,
        "issue_ids": [issue["id"] for issue in issues],
    }


def build_split_report(
    *,
    records: list[CategoryDatasetRecord],
    split: dict[str, list[dict[str, Any]]],
    split_seed: int,
    mode: str,
) -> str:
    category_breakdown = {
        bucket: dict(Counter(item["category"] for item in bucket_records))
        for bucket, bucket_records in split.items()
    }
    locale_breakdown = {
        bucket: dict(Counter(item["locale"] for item in bucket_records))
        for bucket, bucket_records in split.items()
    }
    post_type_breakdown = {
        bucket: dict(Counter(item["post_type"] for item in bucket_records))
        for bucket, bucket_records in split.items()
    }
    lines = [
        "# Phase 11D-A Split Report",
        "",
        f"- Mode: `{mode}`",
        f"- Task: `{ALLOWED_TASK}`",
        f"- Split seed: `{split_seed}`",
        f"- Total validated records: `{len(records)}`",
        f"- Train/val/heldout sizes: `{len(split['train'])}` / `{len(split['val'])}` / `{len(split['heldout'])}`",
        f"- Held-out frozen: `{'true' if mode == 'live' else 'false'}`",
        "",
        "## Category Counts",
    ]
    for bucket in ("train", "val", "heldout"):
        lines.append(f"- {bucket}: `{json.dumps(category_breakdown[bucket], ensure_ascii=False, sort_keys=True)}`")
    lines.extend(["", "## Locale Counts"])
    for bucket in ("train", "val", "heldout"):
        lines.append(f"- {bucket}: `{json.dumps(locale_breakdown[bucket], ensure_ascii=False, sort_keys=True)}`")
    lines.extend(["", "## Post Type Counts"])
    for bucket in ("train", "val", "heldout"):
        lines.append(f"- {bucket}: `{json.dumps(post_type_breakdown[bucket], ensure_ascii=False, sort_keys=True)}`")
    return "\n".join(lines) + "\n"


def build_kaggle_metadata_template(*, title_suffix: str = "dry-run") -> dict[str, Any]:
    return {
        "title": f"phase11d-a-category-qlora-{title_suffix}",
        "id": "REPLACE_WITH_KAGGLE_USERNAME/phase11d-a-category-qlora",
        "licenses": [{"name": "CC0-1.0"}],
        "subtitle": "Synthetic-only campus lost-and-found category dataset for Phase 11D-A",
        "description": (
            "Synthetic-only dataset bundle for suggest_category QLoRA preparation. "
            "No real user data. No model artifacts. Held-out split frozen after first live split."
        ),
        "keywords": ["synthetic", "lost-and-found", "campus", "qwen2.5", "qlora"],
    }


def create_dry_run_scaffold(
    *,
    output_root: Path,
    dataset_dir: Path,
    kaggle_bundle_dir: Path,
    split_seed: int = DEFAULT_SPLIT_SEED,
) -> dict[str, Any]:
    _ensure_output_allowed(output_root=output_root, dataset_dir=dataset_dir, kaggle_bundle_dir=kaggle_bundle_dir)
    _ensure_not_frozen(dataset_dir=dataset_dir)

    dataset_dir.mkdir(parents=True, exist_ok=True)
    kaggle_bundle_dir.mkdir(parents=True, exist_ok=True)

    empty_records: list[CategoryDatasetRecord] = []
    empty_split = {"train": [], "val": [], "heldout": []}
    manifest = build_dataset_manifest(
        mode="dry_run",
        output_root=output_root,
        dataset_dir=dataset_dir,
        kaggle_bundle_dir=kaggle_bundle_dir,
        split_seed=split_seed,
        generated_records=0,
        teacher_calls=0,
        split_frozen=False,
        validation_passed=False,
    )
    pii_report = build_pii_scan_report(empty_records, mode="dry_run")
    split_report = build_split_report(records=empty_records, split=empty_split, split_seed=split_seed, mode="dry_run")
    dataset_info = build_dataset_info()
    kaggle_metadata = build_kaggle_metadata_template()

    _write_json(dataset_dir / DATASET_FILENAME, [])
    _write_json(dataset_dir / TRAIN_FILENAME, [])
    _write_json(dataset_dir / VAL_FILENAME, [])
    _write_json(dataset_dir / HELDOUT_FILENAME, [])
    _write_json(dataset_dir / MANIFEST_FILENAME, manifest)
    _write_json(dataset_dir / PII_SCAN_FILENAME, pii_report)
    (dataset_dir / SPLIT_REPORT_FILENAME).write_text(split_report, encoding="utf-8")
    _write_json(dataset_dir / DATASET_INFO_FILENAME, dataset_info)
    _write_json(kaggle_bundle_dir / KAGGLE_METADATA_TEMPLATE_FILENAME, kaggle_metadata)

    return manifest


def write_live_outputs(
    *,
    records: list[CategoryDatasetRecord],
    output_root: Path,
    dataset_dir: Path,
    kaggle_bundle_dir: Path,
    split_seed: int,
    teacher_calls: int,
    validation_passed: bool = True,
    rejected_batch_count: int = 0,
    rejection_reasons: dict[str, int] | None = None,
    teacher_model: str = DEFAULT_TEACHER_MODEL,
    manifest_extras: dict[str, Any] | None = None,
) -> dict[str, Any]:
    _ensure_output_allowed(output_root=output_root, dataset_dir=dataset_dir, kaggle_bundle_dir=kaggle_bundle_dir)
    if validation_passed:
        _ensure_not_frozen(dataset_dir=dataset_dir)

    split = build_category_split(records, seed=split_seed)
    dataset_dir.mkdir(parents=True, exist_ok=True)
    kaggle_bundle_dir.mkdir(parents=True, exist_ok=True)

    dataset_payload = [record.model_dump() for record in records]
    train_payload = [_to_llamafactory_record(item) for item in split["train"]]
    val_payload = [_to_llamafactory_record(item) for item in split["val"]]
    heldout_payload = [_to_llamafactory_record(item) for item in split["heldout"]]
    manifest = build_dataset_manifest(
        mode="live",
        output_root=output_root,
        dataset_dir=dataset_dir,
        kaggle_bundle_dir=kaggle_bundle_dir,
        split_seed=split_seed,
        generated_records=len(records),
        teacher_calls=teacher_calls,
        split_frozen=validation_passed,
        validation_passed=validation_passed,
        teacher_model=teacher_model,
    )
    if manifest_extras:
        manifest.update(manifest_extras)
    if not validation_passed:
        manifest["rejected_batch_count"] = rejected_batch_count
        manifest["rejection_reasons"] = rejection_reasons or {}
    pii_report = build_pii_scan_report(records, mode="live")
    split_report = build_split_report(records=records, split=split, split_seed=split_seed, mode="live")

    _write_json(dataset_dir / DATASET_FILENAME, dataset_payload)
    _write_json(dataset_dir / TRAIN_FILENAME, train_payload)
    _write_json(dataset_dir / VAL_FILENAME, val_payload)
    _write_json(dataset_dir / HELDOUT_FILENAME, heldout_payload)
    _write_json(dataset_dir / MANIFEST_FILENAME, manifest)
    _write_json(dataset_dir / PII_SCAN_FILENAME, pii_report)
    (dataset_dir / SPLIT_REPORT_FILENAME).write_text(split_report, encoding="utf-8")
    _write_json(dataset_dir / DATASET_INFO_FILENAME, build_dataset_info())
    _write_json(kaggle_bundle_dir / KAGGLE_METADATA_TEMPLATE_FILENAME, build_kaggle_metadata_template(title_suffix="live"))
    return manifest


# ---------------------------------------------------------------------------
# Top-up / resume helpers — used by --resume-live-failure / --top-up-live.
# ---------------------------------------------------------------------------

class TopUpNotAllowedError(RuntimeError):
    """Raised when top-up conditions are not met."""


def _bucket_key(category: str, locale: str, post_type: str) -> str:
    return f"{category}|{locale}|{post_type}"


def compute_missing_buckets(
    existing_records: list[CategoryDatasetRecord],
    *,
    target_per_category: int = DEFAULT_TARGET_PER_CATEGORY,
    vi_per_category: int = DEFAULT_VI_COUNT_PER_CATEGORY,
) -> list[tuple[str, str, str, int]]:
    """Compute the list of (category, locale, post_type, missing_count) tuples.

    Compares the actual distribution in ``existing_records`` against the
    official target distribution to find how many records are still needed
    per sub-bucket. Returns only buckets where ``missing_count > 0``.

    Args:
        existing_records: Already-validated records from the partial dataset.
        target_per_category: Official per-category quota (must stay at 70).
        vi_per_category: Target Vietnamese records per category.

    Returns:
        List of (category, locale, post_type, missing_count) for buckets
        that still need records.
    """
    if target_per_category != DEFAULT_TARGET_PER_CATEGORY:
        raise TopUpNotAllowedError(
            f"target_per_category must remain {DEFAULT_TARGET_PER_CATEGORY} (got {target_per_category})."
        )

    # Build official target for every sub-bucket.
    en_per_category = target_per_category - vi_per_category
    target: dict[str, int] = {}
    for cat in ALLOWED_CATEGORIES:
        for locale, locale_total in (("vi", vi_per_category), ("en", en_per_category)):
            half = locale_total // 2
            remainder = locale_total - 2 * half  # 0 or 1
            target[_bucket_key(cat, locale, "lost")] = half + remainder
            target[_bucket_key(cat, locale, "found")] = half

    # Count actual records.
    actual: dict[str, int] = Counter(
        _bucket_key(r.category, r.locale, r.post_type) for r in existing_records
    )

    missing: list[tuple[str, str, str, int]] = []
    for cat in ALLOWED_CATEGORIES:
        for locale in ALLOWED_LOCALES:
            for post_type in ALLOWED_POST_TYPES:
                key = _bucket_key(cat, locale, post_type)
                gap = target.get(key, 0) - actual.get(key, 0)
                if gap > 0:
                    missing.append((cat, locale, post_type, gap))
    return missing


def load_partial_live_dataset(
    dataset_dir: Path,
) -> tuple[list[CategoryDatasetRecord], dict]:
    """Load and validate an existing partial live_failure dataset.

    Reads ``category_synth_validated_490.json`` and ``dataset_manifest.json``
    from *dataset_dir* and checks top-up preconditions:

    * Manifest must exist with ``mode == 'live_failure'``.
    * ``split_frozen`` must be ``False``.
    * Dataset file must contain at least one record.
    * Every record must pass ``CategoryDatasetRecord`` validation.

    Returns:
        Tuple of (validated_records, manifest_dict).

    Raises:
        TopUpNotAllowedError: when any precondition fails.
        RuntimeError: when JSON is unreadable.
    """
    manifest_path = dataset_dir / MANIFEST_FILENAME
    dataset_path = dataset_dir / DATASET_FILENAME

    if not manifest_path.exists():
        raise TopUpNotAllowedError(
            f"No live_failure manifest found at {manifest_path}. "
            "Run --live-teacher first to generate the initial partial dataset."
        )

    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Manifest JSON is invalid: {manifest_path}") from exc

    if manifest.get("mode") != "live_failure":
        raise TopUpNotAllowedError(
            f"Top-up only allowed when manifest mode is 'live_failure' "
            f"(current mode: '{manifest.get('mode', 'unknown')}')."
        )

    if manifest.get("split_frozen") is True:
        raise TopUpNotAllowedError(
            "Top-up refused: split_frozen=true in existing manifest. "
            "The held-out split is already frozen — no further records can be added."
        )

    if not dataset_path.exists():
        raise TopUpNotAllowedError(
            f"Dataset file not found at {dataset_path}. Cannot resume without existing records."
        )

    try:
        raw_records = json.loads(dataset_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Dataset JSON is invalid: {dataset_path}") from exc

    if not isinstance(raw_records, list) or not raw_records:
        raise TopUpNotAllowedError("Existing dataset file is empty or not a list.")

    validated: list[CategoryDatasetRecord] = []
    seen_ids: set[str] = set()
    for i, raw in enumerate(raw_records):
        try:
            record = CategoryDatasetRecord.model_validate(raw)
        except Exception as exc:  # noqa: BLE001
            raise TopUpNotAllowedError(
                f"Record #{i} failed validation during top-up load: {type(exc).__name__}"
            ) from exc
        if record.id in seen_ids:
            raise TopUpNotAllowedError(f"Duplicate accepted record id detected during top-up load: {record.id}")
        seen_ids.add(record.id)
        validated.append(record)

    return validated, manifest


def load_curated_top_up_examples(curated_top_up_file: Path) -> list[CuratedTopUpExample]:
    """Load curated manual top-up examples from an external JSON file."""
    if not curated_top_up_file.exists():
        raise ValueError(f"Curated top-up file not found: {curated_top_up_file}")

    try:
        payload = json.loads(curated_top_up_file.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Curated top-up JSON is invalid: {curated_top_up_file}") from exc

    raw_examples: Any
    if isinstance(payload, list):
        raw_examples = payload
    elif isinstance(payload, dict) and isinstance(payload.get("examples"), list):
        raw_examples = payload["examples"]
    else:
        raise ValueError("Curated top-up file must be a JSON array or an object with an 'examples' array.")

    if not raw_examples:
        raise ValueError("Curated top-up file must contain at least one example.")

    validated: list[CuratedTopUpExample] = []
    for index, raw in enumerate(raw_examples, start=1):
        try:
            validated.append(CuratedTopUpExample.model_validate(raw))
        except Exception as exc:  # noqa: BLE001
            raise ValueError(
                f"Curated record #{index} failed validation: {type(exc).__name__}: {exc}"
            ) from exc

    return validated


def build_curated_top_up_records(
    *,
    existing_records: list[CategoryDatasetRecord],
    curated_examples: list[CuratedTopUpExample],
    teacher_model: str = "curated_manual_top_up",
) -> list[CategoryDatasetRecord]:
    """Validate curated examples against the current missing official buckets."""
    bucket_remaining = {
        _bucket_key(category, locale, post_type): gap
        for category, locale, post_type, gap in compute_missing_buckets(existing_records)
    }
    if not bucket_remaining:
        raise ValueError("The existing dataset already satisfies all official bucket targets.")

    existing_normalized = {normalize_example_text(record.input_text) for record in existing_records}
    next_ordinal = len(existing_records) + 1
    curated_records: list[CategoryDatasetRecord] = []

    for index, example in enumerate(curated_examples, start=1):
        bucket_key = _bucket_key(example.category, example.locale, example.post_type)
        remaining = bucket_remaining.get(bucket_key, 0)
        if remaining <= 0:
            raise ValueError(
                f"Curated record #{index} does not match a missing bucket or exceeds the missing quota: "
                f"{example.category}|{example.locale}|{example.post_type}"
            )
        if is_near_duplicate(example.input_text, existing_normalized):
            raise ValueError(f"Curated record #{index} is a duplicate or near-duplicate of accepted data.")

        teacher_example = CategoryTeacherExample.model_validate(
            {
                "locale": example.locale,
                "post_type": example.post_type,
                "category": example.category,
                "input_text": example.input_text,
            }
        )
        curated_records.append(
            build_validated_record(
                ordinal=next_ordinal,
                example=teacher_example,
                teacher_model=teacher_model,
            )
        )
        existing_normalized.add(normalize_example_text(example.input_text))
        bucket_remaining[bucket_key] = remaining - 1
        next_ordinal += 1

    unmet = {bucket: remaining for bucket, remaining in bucket_remaining.items() if remaining > 0}
    if unmet:
        unmet_summary = ", ".join(f"{bucket}={remaining}" for bucket, remaining in sorted(unmet.items()))
        raise ValueError(f"Curated top-up file does not fill all missing buckets: {unmet_summary}")

    return curated_records


# ---------------------------------------------------------------------------
# Smoke-mode helpers — isolated from the official generation path.
# ---------------------------------------------------------------------------

def build_smoke_manifest(
    *,
    output_root: Path,
    smoke_dir: Path,
    split_seed: int,
    smoke_per_category: int,
    generated_records: int,
    teacher_calls: int,
    accepted_count: int = 0,
    rejected_batch_count: int = 0,
    rejection_reasons: dict[str, int] | None = None,
    validation_passed: bool = False,
) -> dict[str, Any]:
    """Build a manifest for a smoke run.

    The manifest permanently marks this output as NOT usable for training.
    """
    num_categories = len(ALLOWED_CATEGORIES)
    return {
        "phase": "11D-A",
        "task": ALLOWED_TASK,
        "mode": "smoke_live_teacher",
        "official_dataset": False,
        "usable_for_training": False,
        "split_frozen": False,
        "teacher_model": DEFAULT_TEACHER_MODEL,
        "prompt_version": PROMPT_VERSION,
        "smoke_per_category": smoke_per_category,
        "smoke_target_total": smoke_per_category * num_categories,
        "generated_records": generated_records,
        "accepted_count": accepted_count,
        "rejected_batch_count": rejected_batch_count,
        "rejection_reasons": rejection_reasons or {},
        "split_seed": split_seed,
        "teacher_calls": teacher_calls,
        "validation_passed": validation_passed,
        "output_root": str(output_root),
        "smoke_dir": str(smoke_dir),
        "artifacts": {
            "smoke_dataset": str(smoke_dir / SMOKE_DATASET_FILENAME),
            "smoke_manifest": str(smoke_dir / SMOKE_MANIFEST_FILENAME),
            "pii_scan_report": str(smoke_dir / PII_SCAN_FILENAME),
            "smoke_split_report": str(smoke_dir / SMOKE_SPLIT_REPORT_FILENAME),
        },
    }


def write_smoke_outputs(
    *,
    records: list[CategoryDatasetRecord],
    output_root: Path,
    smoke_per_category: int,
    split_seed: int,
    teacher_calls: int,
    accepted_count: int = 0,
    rejected_batch_count: int = 0,
    rejection_reasons: dict[str, int] | None = None,
    smoke_target_met: bool = False,
) -> dict[str, Any]:
    """Write smoke-run outputs to a dedicated smoke_dataset/ folder.

    Hard guard: raises ValueError if the smoke output directory resolves to
    the official dataset/ directory, preventing any possibility of overwriting
    official dataset files.
    """
    smoke_dir = output_root / SMOKE_OUTPUT_DIR_NAME
    official_dataset_dir = output_root / "dataset"

    if smoke_dir.resolve() == official_dataset_dir.resolve():
        raise ValueError(
            "Smoke output directory must not equal the official dataset directory. "
            f"Smoke dir: {smoke_dir} — Official dir: {official_dataset_dir}"
        )

    smoke_dir.mkdir(parents=True, exist_ok=True)

    split = build_category_split(records, seed=split_seed)
    dataset_payload = [record.model_dump() for record in records]
    pii_report = build_pii_scan_report(records, mode="smoke_live_teacher")
    split_report_text = build_split_report(
        records=records,
        split=split,
        split_seed=split_seed,
        mode="smoke_live_teacher",
    )
    validation_passed = smoke_target_met and not pii_report["issues_found"]
    manifest = build_smoke_manifest(
        output_root=output_root,
        smoke_dir=smoke_dir,
        split_seed=split_seed,
        smoke_per_category=smoke_per_category,
        generated_records=len(records),
        teacher_calls=teacher_calls,
        accepted_count=accepted_count,
        rejected_batch_count=rejected_batch_count,
        rejection_reasons=rejection_reasons,
        validation_passed=validation_passed,
    )

    _write_json(smoke_dir / SMOKE_DATASET_FILENAME, dataset_payload)
    _write_json(smoke_dir / SMOKE_MANIFEST_FILENAME, manifest)
    _write_json(smoke_dir / PII_SCAN_FILENAME, pii_report)
    (smoke_dir / SMOKE_SPLIT_REPORT_FILENAME).write_text(split_report_text, encoding="utf-8")

    return manifest


def _to_llamafactory_record(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": record["id"],
        "instruction": (
            "Classify the synthetic campus lost-and-found post into exactly one allowed category. "
            "Return JSON only in the form {\"category\":\"...\"}."
        ),
        "input": (
            f"locale={record['locale']}\n"
            f"post_type={record['post_type']}\n"
            f"text={record['input_text']}"
        ),
        "output": json.dumps(record["target_json"], ensure_ascii=False),
        "system": "You are a category classifier for synthetic campus lost-and-found posts.",
        "meta": {
            "category": record["category"],
            "locale": record["locale"],
            "post_type": record["post_type"],
            "source": record["source"],
        },
    }


def _write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _build_target_distribution() -> dict[str, Any]:
    return {
        category: {
            "total": DEFAULT_TARGET_PER_CATEGORY,
            "vi": DEFAULT_VI_COUNT_PER_CATEGORY,
            "en": DEFAULT_TARGET_PER_CATEGORY - DEFAULT_VI_COUNT_PER_CATEGORY,
            "lost": DEFAULT_TARGET_PER_CATEGORY // 2,
            "found": DEFAULT_TARGET_PER_CATEGORY // 2,
        }
        for category in ALLOWED_CATEGORIES
    }


def _split_targets_for_category(count: int) -> SplitTargets:
    train = int(count * 0.8)
    val = int(count * 0.1)
    heldout = count - train - val
    return SplitTargets(train=train, val=val, heldout=heldout)


def _pick_bucket_for_group(*, group_size: int, counts: dict[str, int], max_counts: dict[str, int]) -> str:
    for bucket in ("train", "val", "heldout"):
        if counts[bucket] + group_size <= max_counts[bucket]:
            return bucket
    remaining = sorted(
        ((bucket, max_counts[bucket] - counts[bucket]) for bucket in ("heldout", "val", "train")),
        key=lambda item: item[1],
        reverse=True,
    )
    return remaining[0][0]


def _ensure_output_allowed(*, output_root: Path, dataset_dir: Path, kaggle_bundle_dir: Path) -> None:
    expected_dataset = output_root / "dataset"
    expected_bundle = output_root / "kaggle_bundle"
    if dataset_dir != expected_dataset or kaggle_bundle_dir != expected_bundle:
        raise ValueError("dataset_dir and kaggle_bundle_dir must stay under the selected output_root")


def _ensure_not_frozen(*, dataset_dir: Path) -> None:
    manifest_path = dataset_dir / MANIFEST_FILENAME
    if not manifest_path.exists():
        return
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Existing manifest is invalid JSON: {manifest_path}") from exc

    if manifest.get("mode") == "live" and manifest.get("split_frozen") is True:
        raise RuntimeError("Held-out split is already frozen by a previous live run. Refusing to overwrite.")


def _contains_disallowed_full_name(text: str) -> bool:
    if not text:
        return False
    if LOWERCASE_FULL_NAME_PATTERN.search(text):
        return True
    if TITLECASE_VI_FULL_NAME_PATTERN.search(text):
        return True
    for match in ENGLISH_FULL_NAME_PATTERN.finditer(text):
        if match.group(0) not in ENGLISH_NAME_STOPWORDS:
            return True
    return False


def _contains_forbidden_first_person_pronoun(text: str) -> bool:
    casefolded = text.casefold()
    for pattern in FORBIDDEN_FIRST_PERSON_PATTERNS:
        if pattern.search(text) or pattern.search(casefolded):
            return True
    return False
