from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from typing import Any

import httpx

from app.models.enums import PostCategory, enum_values
from app.services.sanitizer import (
    LOWERCASE_FULL_NAME_PATTERN,
    contains_raw_pii,
    sanitize_text,
)
from app.training.phase11c.schemas import ALLOWED_TASKS, validate_target_json


CATEGORY_VALUES = tuple(enum_values(PostCategory))
UPPER_VI = "A-ZÀÁÂÃÈÉÊÌÍÒÓÔÕÙÚĂĐĨŨƠƯẠẢẤẦẨẪẬẮẰẲẴẶẸẺẼẾỀỂỄỆỈỊỌỎỐỒỔỖỘỚỜỞỠỢỤỦỨỪỬỮỰỲÝỶỸ"
LOWER_VI = "a-zàáâãèéêìíòóôõùúăđĩũơưạảấầẩẫậắằẳẵặẹẻẽếềểễệỉịọỏốồổỗộớờởỡợụủứừửữựỳýỷỹ"
TITLECASE_VI_FULL_NAME_PATTERN = re.compile(
    rf"\b(?:Nguyen|Nguyễn|Tran|Trần|Le|Lê|Pham|Phạm|Phan|Huynh|Huỳnh|Hoang|Hoàng|Vu|Vũ|Vo|Võ|Dang|Đặng|Bui|Bùi|Do|Đỗ|Ho|Hồ|Ngo|Ngô|Duong|Dương|Ly|Lý)"
    rf"(?:\s+[A-ZÀÁÂÃÈÉÊÌÍÒÓÔÕÙÚĂĐĨŨƠƯẠẢẤẦẨẪẬẮẰẲẴẶẸẺẼẾỀỂỄỆỈỊỌỎỐỒỔỖỘỚỜỞỠỢỤỦỨỪỬỮỰỲÝỶỸ][{LOWER_VI}]+){{1,3}}\b"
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


class TeacherConfigError(RuntimeError):
    """Raised when teacher configuration is missing or invalid."""


class TeacherValidationError(ValueError):
    """Raised when teacher JSON is malformed or unsafe."""


@dataclass(frozen=True)
class TeacherClientConfig:
    api_key: str | None
    model: str
    base_url: str
    timeout_seconds: float = 30.0

    @classmethod
    def from_env(cls) -> "TeacherClientConfig":
        return cls(
            api_key=os.getenv("DEEPSEEK_API_KEY"),
            model=os.getenv("DEEPSEEK_MODEL", "deepseek-v4-pro"),
            base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
        )

    def ensure_ready(self) -> None:
        if self.api_key:
            return
        raise TeacherConfigError(
            "Missing DEEPSEEK_API_KEY. Set it in the environment before running teacher generation. "
            "Example (PowerShell): $env:DEEPSEEK_API_KEY='set-in-shell-only'"
        )

    def ensure_ready_or_exit(self) -> None:
        try:
            self.ensure_ready()
        except TeacherConfigError as exc:
            raise SystemExit(str(exc)) from exc


class DeepSeekTeacherClient:
    def __init__(self, config: TeacherClientConfig | None = None) -> None:
        self.config = config or TeacherClientConfig.from_env()

    def ensure_ready_or_exit(self) -> None:
        self.config.ensure_ready_or_exit()

    def generate(self, task: str, input_text: str, locale: str, category: str) -> dict[str, Any]:
        self.config.ensure_ready()
        if task not in ALLOWED_TASKS:
            raise TeacherValidationError(f"Unsupported task: {task}")
        if category not in CATEGORY_VALUES:
            raise TeacherValidationError(f"Unsupported category: {category}")
        if not input_text:
            raise TeacherValidationError("input_text is required.")

        prompt = self._build_prompt(task=task, input_text=input_text, locale=locale, category=category)
        payload = {
            "model": self.config.model,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are generating synthetic lost-and-found training data. "
                        "Never include raw PII. Reply with JSON only."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
        }
        response = httpx.post(
            f"{self.config.base_url.rstrip('/')}/chat/completions",
            headers={
                "Authorization": f"Bearer {self.config.api_key}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=self.config.timeout_seconds,
        )
        response.raise_for_status()
        data = response.json()
        raw_content = data["choices"][0]["message"]["content"]
        return parse_teacher_response(task=task, raw_content=raw_content)

    @staticmethod
    def _build_prompt(task: str, input_text: str, locale: str, category: str) -> str:
        base_rules = (
            "Input is synthetic only. Do not infer or invent real people. "
            "Do not output phone numbers, emails, MSSV, CCCD, license plates, or full names. "
            "All responses must be compact JSON objects."
        )
        if task == "rewrite_public_post":
            return (
                f"{base_rules}\n"
                f"Task: rewrite_public_post\n"
                f"Locale: {locale}\n"
                f"Category: {category}\n"
                f"Return: {{\"rewritten_text\": \"...\"}}\n"
                f"Input:\n{input_text}"
            )
        if task == "suggest_category":
            return (
                f"{base_rules}\n"
                f"Task: suggest_category\n"
                f"Locale: {locale}\n"
                f"Return: {{\"category\": \"one-of-{', '.join(CATEGORY_VALUES)}\"}}\n"
                f"Input:\n{input_text}"
            )
        return (
            f"{base_rules}\n"
            f"Task: detect_soft_pii\n"
            f"Locale: {locale}\n"
            f"Return: {{\"contains_soft_pii\": true|false, \"signals\": ["
            "\"room_number\", \"schedule_detail\", \"social_handle\", \"delivery_hint\", "
            "\"specific_meeting_point\", \"named_contact\", \"class_section\", \"other_context\"]}}\n"
            f"Input:\n{input_text}"
        )


def parse_teacher_response(task: str, raw_content: str) -> dict[str, Any]:
    try:
        payload = json.loads(raw_content)
    except json.JSONDecodeError as exc:
        raise TeacherValidationError("Teacher response is not valid JSON.") from exc

    if not isinstance(payload, dict):
        raise TeacherValidationError("Teacher response must be a JSON object.")

    try:
        validated = validate_target_json(task, payload)
    except ValueError as exc:
        raise TeacherValidationError(str(exc)) from exc
    for value in _iter_string_values(validated):
        if contains_raw_pii(value):
            raise TeacherValidationError("Teacher response contains raw PII.")
        if _contains_disallowed_full_name(value):
            raise TeacherValidationError("Teacher response contains a full name.")
        if sanitize_text(value) != value:
            raise TeacherValidationError("Teacher response contains uncensored identifying text.")
    return validated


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
