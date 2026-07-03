from __future__ import annotations

import base64
import json
import logging
import time
from dataclasses import dataclass
from typing import Literal, Protocol, TypedDict

import httpx

from app.models.enums import PostCategory, enum_values
from app.services.category_output_parser import parse_category_output, parse_json_object_output
from app.services.sanitizer import contains_raw_pii, sanitize_text


logger = logging.getLogger(__name__)

VisionSource = Literal["ai", "fallback", "disabled"]
LocalAIMode = Literal["disabled", "local_demo", "internal_server"]
DEFAULT_CATEGORY_CANDIDATES = tuple(enum_values(PostCategory))


class VisionSuggestionResult(TypedDict):
    ok: bool
    category: str
    description: str
    source: VisionSource
    reason: str
    latency_ms: int | None


@dataclass(frozen=True)
class VisionSuggestionRequest:
    image_bytes: bytes
    locale: str = "vi"


class VisionAIClient(Protocol):
    def generate_vision_output(
        self,
        *,
        prompt: str,
        image_bytes: bytes,
        timeout_ms: int,
        mode: LocalAIMode,
        model: str,
        model_path: str | None,
        url: str,
    ) -> str:
        """Return raw model output for the vision contract."""


class VisionSettings(Protocol):
    use_local_ai: bool
    local_ai_mode: LocalAIMode
    local_ai_model: str
    local_ai_timeout_ms: int
    local_ai_model_path: str | None
    local_ai_url: str


class HttpVisionClient:
    def generate_vision_output(
        self,
        *,
        prompt: str,
        image_bytes: bytes,
        timeout_ms: int,
        mode: LocalAIMode,
        model: str,
        model_path: str | None,
        url: str,
    ) -> str:
        payload = {
            "model": model,
            "prompt": prompt,
            "images": [base64.b64encode(image_bytes).decode("ascii")],
            "stream": False,
            "options": {"temperature": 0.0},
        }

        # LOCAL_AI_MODEL_PATH is config-only in this task. It is reserved for a
        # future external launcher path and is never loaded from this repo here.
        _ = (mode, model_path)

        response = httpx.post(
            f"{url.rstrip('/')}/api/generate",
            json=payload,
            timeout=timeout_ms / 1000.0,
        )
        response.raise_for_status()
        data = response.json()
        raw_output = data.get("response")
        if not isinstance(raw_output, str):
            raise RuntimeError("Vision AI response missing string 'response' field.")
        return raw_output


def suggest_vision_autofill(
    request: VisionSuggestionRequest,
    *,
    client: VisionAIClient | None = None,
    settings: VisionSettings,
) -> VisionSuggestionResult:
    mode = settings.local_ai_mode

    if not settings.use_local_ai or mode == "disabled":
        return _result(
            ok=False,
            category="",
            description="",
            source="disabled",
            reason="disabled",
            latency_ms=None,
        )

    prompt = _build_prompt(locale=request.locale, category_candidates=DEFAULT_CATEGORY_CANDIDATES)
    ai_client = client or HttpVisionClient()
    started = time.perf_counter()

    try:
        raw_output = ai_client.generate_vision_output(
            prompt=prompt,
            image_bytes=request.image_bytes,
            timeout_ms=settings.local_ai_timeout_ms,
            mode=mode,
            model=settings.local_ai_model,
            model_path=settings.local_ai_model_path,
            url=settings.local_ai_url,
        )
    except TimeoutError:
        latency_ms = _elapsed_ms(started)
        _log_result(mode=mode, source="fallback", reason="fallback_timeout", latency_ms=latency_ms)
        return _result(
            ok=False,
            category="",
            description="",
            source="fallback",
            reason="fallback_timeout",
            latency_ms=latency_ms,
        )
    except httpx.TimeoutException:
        latency_ms = _elapsed_ms(started)
        _log_result(mode=mode, source="fallback", reason="fallback_timeout", latency_ms=latency_ms)
        return _result(
            ok=False,
            category="",
            description="",
            source="fallback",
            reason="fallback_timeout",
            latency_ms=latency_ms,
        )
    except Exception:
        latency_ms = _elapsed_ms(started)
        logger.exception(
            "Vision AI request failed.",
            extra={"mode": mode, "latency_ms": latency_ms},
        )
        return _result(
            ok=False,
            category="",
            description="",
            source="fallback",
            reason="fallback_ai_error",
            latency_ms=latency_ms,
        )

    latency_ms = _elapsed_ms(started)
    parsed = parse_json_object_output(raw_output)
    if not parsed["ok"] or parsed["payload"] is None:
        reason = _map_parser_reason(parsed["reason"])
        _log_result(mode=mode, source="fallback", reason=reason, latency_ms=latency_ms)
        return _result(
            ok=False,
            category="",
            description="",
            source="fallback",
            reason=reason,
            latency_ms=latency_ms,
        )

    contract_ok, category, description = _extract_fields(parsed["payload"])
    if not contract_ok:
        _log_result(mode=mode, source="fallback", reason="fallback_malformed_output", latency_ms=latency_ms)
        return _result(
            ok=False,
            category="",
            description="",
            source="fallback",
            reason="fallback_malformed_output",
            latency_ms=latency_ms,
        )

    if not category and not description:
        _log_result(
            mode=mode,
            source="fallback",
            reason="fallback_empty_suggestion",
            latency_ms=latency_ms,
        )
        return _result(
            ok=False,
            category="",
            description="",
            source="fallback",
            reason="fallback_empty_suggestion",
            latency_ms=latency_ms,
        )

    _log_result(mode=mode, source="ai", reason="ok", latency_ms=latency_ms)
    return _result(
        ok=True,
        category=category,
        description=description,
        source="ai",
        reason="ok",
        latency_ms=latency_ms,
    )


def _extract_fields(payload: dict[str, object]) -> tuple[bool, str, str]:
    if set(payload.keys()) != {"category", "description"}:
        return False, "", ""

    raw_category = payload.get("category")
    raw_description = payload.get("description")

    category = _validate_category(raw_category)
    description = _sanitize_description(raw_description)
    return True, category, description


def _validate_category(raw_category: object) -> str:
    if not isinstance(raw_category, str):
        return ""

    parsed_category = parse_category_output(json.dumps({"category": raw_category}, ensure_ascii=False))
    if not parsed_category["ok"] or parsed_category["category"] not in DEFAULT_CATEGORY_CANDIDATES:
        return ""
    return parsed_category["category"] or ""


def _sanitize_description(raw_description: object) -> str:
    if not isinstance(raw_description, str):
        return ""

    stripped = raw_description.strip()
    if not stripped:
        return ""
    if contains_raw_pii(stripped):
        return ""

    sanitized = (sanitize_text(stripped) or "").strip()
    if not sanitized:
        return ""
    if contains_raw_pii(sanitized):
        return ""
    return sanitized


def _build_prompt(*, locale: str, category_candidates: tuple[str, ...]) -> str:
    return (
        "You are filling a campus lost-and-found draft from one already-redacted image.\n"
        "Output exactly one JSON object with exactly two keys: \"category\" and \"description\".\n"
        f"Allowed categories: {', '.join(category_candidates)}\n"
        f"Locale: {locale}\n"
        "Do not include prose, markdown, wrapper text, or additional keys.\n"
        "Description must stay short, factual, and must not invent identity details.\n"
    )


def _map_parser_reason(reason: str) -> str:
    if reason == "unknown_category":
        return "fallback_unknown_category"
    if reason == "pii_detected":
        return "fallback_pii_detected"
    if reason == "unsafe_output":
        return "fallback_unsafe_output"
    return "fallback_malformed_output"


def _elapsed_ms(started: float) -> int:
    return max(0, int(round((time.perf_counter() - started) * 1000)))


def _log_result(
    *,
    mode: LocalAIMode,
    source: VisionSource,
    reason: str,
    latency_ms: int | None,
) -> None:
    logger.info(
        "Vision AI contract result.",
        extra={
            "mode": mode,
            "source": source,
            "reason": reason,
            "latency_ms": latency_ms,
        },
    )


def _result(
    *,
    ok: bool,
    category: str,
    description: str,
    source: VisionSource,
    reason: str,
    latency_ms: int | None,
) -> VisionSuggestionResult:
    return {
        "ok": ok,
        "category": category,
        "description": description,
        "source": source,
        "reason": reason,
        "latency_ms": latency_ms,
    }
