from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, field
from typing import Literal, Protocol, TypedDict

import httpx

from app.models.enums import PostCategory, enum_values
from app.services.ai_provider import get_provider_client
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
    image_mime_type: str = "image/jpeg"
    locale: str = "vi"
    # M3.4 Option A: pre-sanitized OCR text for the hosted-provider (text-only) path.
    # When non-empty, the DeepSeekVisionClient uses this text in the prompt and sends
    # NO image bytes to any hosted provider. The Ollama/Gemma local pixel path ignores
    # this field and continues to use image_bytes directly.
    ocr_text: str = field(default="")


class VisionAIClient(Protocol):
    def generate_vision_output(
        self,
        *,
        prompt: str,
        image_bytes: bytes,
        image_mime_type: str,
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
    local_ai_provider: str
    local_ai_model: str
    local_ai_timeout_ms: int
    local_ai_model_path: str | None
    local_ai_url: str


class HttpVisionClient:
    """Default `VisionAIClient` for local Ollama/Gemma pixel-image vision.

    Delegates to `OllamaProvider` which sends image bytes (base64) to the
    local Ollama API. This is the existing pixel-vision path and must remain
    working. It is NOT used with DeepSeek; see `DeepSeekVisionClient` for
    that path.
    """

    def __init__(self, provider_name: str = "ollama") -> None:
        self._provider_name = provider_name

    def generate_vision_output(
        self,
        *,
        prompt: str,
        image_bytes: bytes,
        image_mime_type: str,
        timeout_ms: int,
        mode: LocalAIMode,
        model: str,
        model_path: str | None,
        url: str,
    ) -> str:
        provider = get_provider_client(self._provider_name)
        return provider.generate(
            prompt=prompt,
            image_bytes=image_bytes,
            image_mime_type=image_mime_type,
            timeout_ms=timeout_ms,
            mode=mode,
            model=model,
            model_path=model_path,
            url=url,
        )


class DeepSeekVisionClient:
    """M3.4 Option A: hosted vision via OCR text → DeepSeek text reasoning.

    Pixel egress rule (non-negotiable, D2 / D4):
    - Image bytes are NEVER passed to DeepSeek.
    - Only pre-sanitized OCR text is embedded in the prompt.
    - DeepSeekProvider.generate() enforces this at the wire level too
      (it raises RuntimeError if image_bytes is not None).

    This client is selected automatically by `suggest_vision_autofill` when
    the configured provider is "deepseek".  The local Ollama/Gemma pixel path
    (`HttpVisionClient`) is completely unaffected.
    """

    def __init__(self) -> None:
        self._captured_prompt: str = ""  # test-readable; never logged

    def generate_vision_output(
        self,
        *,
        prompt: str,
        image_bytes: bytes,
        image_mime_type: str,
        timeout_ms: int,
        mode: LocalAIMode,
        model: str,
        model_path: str | None,
        url: str,
    ) -> str:
        """Text-only call: image_bytes argument is accepted to satisfy the
        Protocol but is NEVER forwarded to DeepSeek.  The sanitized OCR text
        is already embedded in `prompt` by `suggest_vision_autofill`; we pass
        `image_bytes=None` to the provider so it enforces the egress rule.
        """
        provider = get_provider_client("deepseek")
        self._captured_prompt = prompt  # store for test introspection only
        # image_bytes=None enforces the DeepSeekProvider hard-reject on pixels
        return provider.generate(
            prompt=prompt,
            image_bytes=None,
            image_mime_type=None,
            timeout_ms=timeout_ms,
            mode=mode,
            model=model,
            model_path=model_path,
            url=url,
        )


def _select_client(provider_name: str) -> VisionAIClient:
    """Return the appropriate VisionAIClient for the configured provider.

    - "deepseek" → DeepSeekVisionClient (OCR-text-only, no pixel egress)
    - everything else → HttpVisionClient (Ollama pixel-image path)
    """
    if provider_name == "deepseek":
        return DeepSeekVisionClient()
    return HttpVisionClient(provider_name=provider_name)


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

    provider_name = _resolve_vision_provider(settings)

    # --- M3.4 Option A: OCR-to-DeepSeek text path ---
    # When provider=deepseek, the hosted path requires sanitized OCR text.
    # If no OCR text is available, we cannot call DeepSeek — fail clean.
    if provider_name == "deepseek" and client is None:
        if not request.ocr_text:
            _log_result(
                mode=mode,
                source="fallback",
                reason="fallback_ocr_empty",
                latency_ms=None,
            )
            return _result(
                ok=False,
                category="",
                description="",
                source="fallback",
                reason="fallback_ocr_empty",
                latency_ms=None,
            )
        # Build a text-reasoning prompt that embeds the sanitized OCR text.
        prompt = _build_deepseek_prompt(
            locale=request.locale,
            category_candidates=DEFAULT_CATEGORY_CANDIDATES,
            ocr_text=request.ocr_text,
        )
    else:
        prompt = _build_prompt(locale=request.locale, category_candidates=DEFAULT_CATEGORY_CANDIDATES)

    ai_client: VisionAIClient = client or _select_client(provider_name)
    started = time.perf_counter()

    try:
        raw_output = ai_client.generate_vision_output(
            prompt=prompt,
            image_bytes=request.image_bytes,
            image_mime_type=request.image_mime_type,
            timeout_ms=_resolve_vision_timeout_ms(settings),
            mode=mode,
            model=_resolve_vision_model(settings),
            model_path=_resolve_vision_model_path(settings),
            url=_resolve_vision_url(settings),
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


def _resolve_vision_provider(settings: VisionSettings) -> str:
    return getattr(settings, "ai_vision_provider", None) or getattr(settings, "local_ai_provider", "ollama")


def _resolve_vision_model(settings: VisionSettings) -> str:
    return getattr(settings, "ai_vision_model", None) or getattr(settings, "local_ai_model", "gemma3:4b")


def _resolve_vision_model_path(settings: VisionSettings) -> str | None:
    ai_specific = getattr(settings, "ai_vision_model_path", None)
    if ai_specific is not None:
        return ai_specific
    return getattr(settings, "local_ai_model_path", None)


def _resolve_vision_url(settings: VisionSettings) -> str:
    return getattr(settings, "ai_vision_url", None) or getattr(
        settings, "local_ai_url", "http://localhost:11434"
    )


def _resolve_vision_timeout_ms(settings: VisionSettings) -> int:
    return int(getattr(settings, "local_ai_timeout_ms", 12000))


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
    """Prompt for local Ollama/Gemma pixel-image vision (existing path)."""
    return (
        "You are filling a campus lost-and-found draft from one already-redacted image.\n"
        "Output exactly one JSON object with exactly two keys: \"category\" and \"description\".\n"
        f"Allowed categories: {', '.join(category_candidates)}\n"
        f"Locale: {locale}\n"
        "Do not include prose, markdown, wrapper text, or additional keys.\n"
        "Description must stay short, factual, and must not invent identity details.\n"
    )


def _build_deepseek_prompt(
    *,
    locale: str,
    category_candidates: tuple[str, ...],
    ocr_text: str,
) -> str:
    """M3.4 Option A: text-reasoning prompt for the DeepSeek hosted path.

    Contains ONLY the sanitized OCR text — no image bytes, no base64, no
    pixel-derived binary.  Raw PII has already been removed by the sanitizer
    before this function is called; the sanitized text is safe to send.
    """
    return (
        "You are filling a campus lost-and-found draft.\n"
        "The following text was extracted from a photo by local OCR and has been "
        "automatically sanitized to remove personal identifiers.\n"
        "Output exactly one JSON object with exactly two keys: \"category\" and \"description\".\n"
        f"Allowed categories: {', '.join(category_candidates)}\n"
        f"Locale: {locale}\n"
        "Do not include prose, markdown, wrapper text, or additional keys.\n"
        "Description must stay short, factual, and must not invent identity details.\n"
        f"OCR text:\n{ocr_text}\n"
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
