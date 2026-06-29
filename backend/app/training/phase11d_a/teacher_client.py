from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any

import httpx

from app.training.phase11d_a.constants import (
    ALLOWED_CATEGORIES,
    ALLOWED_LOCALES,
    ALLOWED_POST_TYPES,
    ALLOWED_TEACHER_MODELS,
    DEFAULT_TEACHER_MODEL,
    PROMPT_RULES,
    PROMPT_VERSION,
    SAFE_PROMPT_VARIANT,
    SYSTEM_PROMPT,
)


class TeacherConfigError(RuntimeError):
    """Raised when the DeepSeek teacher client is not configured."""


class TeacherValidationError(ValueError):
    """Raised when teacher output is malformed or unsafe."""


@dataclass(frozen=True)
class DeepSeekTeacherConfig:
    api_key: str | None
    model: str = DEFAULT_TEACHER_MODEL
    base_url: str = "https://api.deepseek.com"
    timeout_seconds: float = 45.0

    @classmethod
    def from_env(cls, *, model_override: str | None = None) -> "DeepSeekTeacherConfig":
        """Build config from environment, optionally overriding the model.

        Priority order for model selection:
          1. ``model_override`` argument (e.g. from --teacher-model CLI flag)
          2. ``DEEPSEEK_TEACHER_MODEL`` environment variable
          3. ``DEFAULT_TEACHER_MODEL`` constant (deepseek-v4-pro)

        Raises ``TeacherConfigError`` if the resolved model is not in
        ``ALLOWED_TEACHER_MODELS``.
        """
        resolved_model = (
            model_override
            or os.getenv("DEEPSEEK_TEACHER_MODEL")
            or DEFAULT_TEACHER_MODEL
        )
        if resolved_model not in ALLOWED_TEACHER_MODELS:
            raise TeacherConfigError(
                f"Invalid teacher model '{resolved_model}'. "
                f"Allowed models: {', '.join(ALLOWED_TEACHER_MODELS)}."
            )
        return cls(
            api_key=os.getenv("DEEPSEEK_API_KEY"),
            model=resolved_model,
            base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
        )

    def ensure_ready(self) -> None:
        if self.api_key:
            return
        raise TeacherConfigError(
            "Missing DEEPSEEK_API_KEY. Set it in the shell environment only before live synthetic generation. "
            "Example (PowerShell): $env:DEEPSEEK_API_KEY='set-in-shell-only'"
        )

    def ensure_ready_or_exit(self) -> None:
        try:
            self.ensure_ready()
        except TeacherConfigError as exc:
            raise SystemExit(str(exc)) from exc


def build_category_generation_prompt(
    *,
    category: str,
    locale: str,
    post_type: str,
    count: int,
    batch_index: int,
    safe_variant: bool = False,
) -> str:
    """Build a teacher generation prompt.

    Args:
        safe_variant: When ``True``, injects ``SAFE_PROMPT_VARIANT`` guidance
            to encourage neutral item-only descriptions for difficult buckets
            (avoids first-person pronouns and contact/ownership phrases).
    """
    if category not in ALLOWED_CATEGORIES:
        raise TeacherValidationError(f"Unsupported category: {category}")
    if locale not in ALLOWED_LOCALES:
        raise TeacherValidationError(f"Unsupported locale: {locale}")
    if post_type not in ALLOWED_POST_TYPES:
        raise TeacherValidationError(f"Unsupported post_type: {post_type}")
    if count <= 0:
        raise TeacherValidationError("count must be positive")

    rules = "\n".join(f"- {item}" for item in PROMPT_RULES)
    locale_hint = "Vietnamese-majority style" if locale == "vi" else "Natural English style"
    post_type_hint = "owner asking for help" if post_type == "lost" else "finder describing the item"
    variant_block = f"\n{SAFE_PROMPT_VARIANT}" if safe_variant else ""
    return (
        f"Prompt version: {PROMPT_VERSION}\n"
        f"Batch index: {batch_index}\n"
        f"Generate exactly {count} synthetic campus lost-and-found examples.\n"
        f"Target category: {category}\n"
        f"Locale: {locale} ({locale_hint})\n"
        f"Post type: {post_type} ({post_type_hint})\n"
        "Output schema:\n"
        "{\n"
        '  "examples": [\n'
        "    {\n"
        '      "locale": "vi|en",\n'
        '      "post_type": "lost|found",\n'
        '      "category": "student_card|wallet|phone|key|electronics|vehicle_related|other",\n'
        '      "input_text": "synthetic campus lost-and-found post text only"\n'
        "    }\n"
        "  ]\n"
        "}\n"
        "Rules:\n"
        f"{rules}{variant_block}\n"
        "Ensure all examples match the requested locale, post_type, and category exactly."
    )


class DeepSeekCategoryTeacherClient:
    def __init__(self, config: DeepSeekTeacherConfig | None = None) -> None:
        self.config = config or DeepSeekTeacherConfig.from_env()

    def ensure_ready_or_exit(self) -> None:
        self.config.ensure_ready_or_exit()

    def generate_examples(
        self,
        *,
        category: str,
        locale: str,
        post_type: str,
        count: int,
        batch_index: int,
        safe_variant: bool = False,
    ) -> str:
        self.config.ensure_ready()
        prompt = build_category_generation_prompt(
            category=category,
            locale=locale,
            post_type=post_type,
            count=count,
            batch_index=batch_index,
            safe_variant=safe_variant,
        )
        payload: dict[str, Any] = {
            "model": self.config.model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.8,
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
        try:
            return data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            snippet = json.dumps(data)[:240]
            raise TeacherValidationError(f"Unexpected DeepSeek response envelope: {snippet}") from exc
