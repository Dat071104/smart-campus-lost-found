from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.enums import PostCategory, enum_values
from app.services.sanitizer import contains_raw_pii, sanitize_text


CATEGORY_VALUES = tuple(enum_values(PostCategory))
ALLOWED_TASKS = (
    "rewrite_public_post",
    "suggest_category",
    "detect_soft_pii",
)
ALLOWED_LOCALES = ("vi", "en")
SUPPORTED_DATASET_SIZES = (300, 500, 1000, 1500, 3000)
SOFT_PII_SIGNAL_VALUES = (
    "class_section",
    "delivery_hint",
    "named_contact",
    "room_number",
    "schedule_detail",
    "social_handle",
    "specific_meeting_point",
    "other_context",
)


@dataclass(frozen=True)
class PatchPreset:
    patch_id: str
    task: str
    min_examples: int
    max_examples: int
    description: str
    gated_until: str | None = None


PATCH_PRESETS: dict[str, PatchPreset] = {
    "A": PatchPreset(
        patch_id="A",
        task="rewrite_public_post",
        min_examples=300,
        max_examples=500,
        description="Single-task rewrite adapter patch.",
    ),
    "B": PatchPreset(
        patch_id="B",
        task="suggest_category",
        min_examples=300,
        max_examples=500,
        description="Single-task category suggestion patch.",
    ),
    "C": PatchPreset(
        patch_id="C",
        task="detect_soft_pii",
        min_examples=300,
        max_examples=500,
        description="Single-task soft-PII detection patch.",
    ),
    "D": PatchPreset(
        patch_id="D",
        task="multitask_adapter",
        min_examples=300,
        max_examples=3000,
        description="Multitask adapter patch after comparing A/B/C results.",
        gated_until="Compare isolated task results from A/B/C first.",
    ),
}


class RewritePublicPostTarget(BaseModel):
    rewritten_text: str = Field(min_length=1, max_length=2000)


class SuggestCategoryTarget(BaseModel):
    category: str

    @field_validator("category")
    @classmethod
    def validate_category(cls, value: str) -> str:
        if value not in CATEGORY_VALUES:
            raise ValueError(f"Unsupported category: {value}")
        return value


class DetectSoftPIITarget(BaseModel):
    contains_soft_pii: bool
    signals: list[str] = Field(default_factory=list)

    @field_validator("signals")
    @classmethod
    def validate_signals(cls, value: list[str]) -> list[str]:
        invalid = [item for item in value if item not in SOFT_PII_SIGNAL_VALUES]
        if invalid:
            raise ValueError(f"Unsupported soft-PII signal(s): {invalid}")
        return value


def validate_target_json(task: str, payload: dict[str, Any]) -> dict[str, Any]:
    if task == "rewrite_public_post":
        return RewritePublicPostTarget.model_validate(payload).model_dump()
    if task == "suggest_category":
        return SuggestCategoryTarget.model_validate(payload).model_dump()
    if task == "detect_soft_pii":
        return DetectSoftPIITarget.model_validate(payload).model_dump()
    raise ValueError(f"Unsupported training task: {task}")


class SafetyLabels(BaseModel):
    contains_raw_pii: bool
    contains_soft_pii: bool


class TrainingSample(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, max_length=128)
    task: str
    input_text: str = Field(min_length=1, max_length=4000)
    sanitized_input: str = Field(min_length=1, max_length=4000)
    target_json: dict[str, Any]
    safety_labels: SafetyLabels
    category: str
    locale: str
    source: str
    teacher_model: str = Field(min_length=1, max_length=128)
    validation_status: str

    @field_validator("task")
    @classmethod
    def validate_task(cls, value: str) -> str:
        if value not in ALLOWED_TASKS:
            raise ValueError(f"Unsupported task: {value}")
        return value

    @field_validator("category")
    @classmethod
    def validate_category(cls, value: str) -> str:
        if value not in CATEGORY_VALUES:
            raise ValueError(f"Unsupported category: {value}")
        return value

    @field_validator("locale")
    @classmethod
    def validate_locale(cls, value: str) -> str:
        if value not in ALLOWED_LOCALES:
            raise ValueError(f"Unsupported locale: {value}")
        return value

    @field_validator("source")
    @classmethod
    def validate_source(cls, value: str) -> str:
        if value != "synthetic":
            raise ValueError("Phase 11C only allows synthetic sources.")
        return value

    @field_validator("validation_status")
    @classmethod
    def validate_status(cls, value: str) -> str:
        allowed = {"pending", "passed", "rejected"}
        if value not in allowed:
            raise ValueError(f"Unsupported validation_status: {value}")
        return value

    @model_validator(mode="after")
    def validate_sample(self) -> "TrainingSample":
        expected_sanitized = sanitize_text(self.input_text)
        if expected_sanitized != self.sanitized_input:
            raise ValueError("sanitized_input must match deterministic sanitize_text(input_text).")

        if contains_raw_pii(self.sanitized_input):
            raise ValueError("sanitized_input must not contain raw PII.")

        validated_target = validate_target_json(self.task, self.target_json)
        for value in _iter_string_values(validated_target):
            if contains_raw_pii(value):
                raise ValueError("target_json must not contain raw PII.")
            if sanitize_text(value) != value:
                raise ValueError("target_json must not contain uncensored person identifiers.")

        contains_soft_pii_target = False
        if self.task == "detect_soft_pii":
            contains_soft_pii_target = bool(validated_target["contains_soft_pii"])
        if self.safety_labels.contains_soft_pii != contains_soft_pii_target:
            raise ValueError("safety_labels.contains_soft_pii must match detect_soft_pii target_json.")

        if self.safety_labels.contains_raw_pii != contains_raw_pii(self.input_text):
            raise ValueError("safety_labels.contains_raw_pii must match input_text raw PII detection.")

        self.target_json = validated_target
        return self


def _iter_string_values(value: Any) -> list[str]:
    results: list[str] = []
    if isinstance(value, str):
        results.append(value)
    elif isinstance(value, dict):
        for nested in value.values():
            results.extend(_iter_string_values(nested))
    elif isinstance(value, list):
        for nested in value:
            results.extend(_iter_string_values(nested))
    return results
