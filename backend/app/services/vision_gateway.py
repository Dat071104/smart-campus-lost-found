from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, field
from typing import Literal, Protocol, TypedDict

import httpx

from app.models.enums import PostCategory, enum_values
from app.services.ai_key_pool import run_with_provider_key_pool
from app.services.ai_provider import get_provider_client
from app.services.category_output_parser import parse_category_output, parse_json_object_output
from app.services.sanitizer import contains_raw_pii, sanitize_text


logger = logging.getLogger(__name__)

VisionSource = Literal["ai", "fallback", "disabled"]
LocalAIMode = Literal["disabled", "local_demo", "internal_server"]
DEFAULT_CATEGORY_CANDIDATES = tuple(enum_values(PostCategory))
# Hosted pixel-capable vision providers eligible for automatic local final fallback.
HOSTED_PIXEL_VISION_PROVIDERS = frozenset({"glm", "gemini"})


class VisionSuggestionResult(TypedDict):
    ok: bool
    category: str
    description: str
    source: VisionSource
    reason: str
    latency_ms: int | None
    # Stage B — expanded autofill fields (all optional, empty defaults)
    location_text: str
    event_time_start: str
    event_time_end: str
    assistant_hint: str
    missing_fields: list[str]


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
        api_key: str | None = None,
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


@dataclass(frozen=True)
class _VisionAttempt:
    provider: str
    model: str
    url: str
    model_path: str | None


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
        api_key: str | None = None,
    ) -> str:
        provider = get_provider_client(self._provider_name)
        kwargs: dict[str, object] = {
            "prompt": prompt,
            "image_bytes": image_bytes,
            "image_mime_type": image_mime_type,
            "timeout_ms": timeout_ms,
            "mode": mode,
            "model": model,
            "model_path": model_path,
            "url": url,
        }
        if api_key is not None:
            kwargs["api_key"] = api_key
        return provider.generate(**kwargs)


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
        api_key: str | None = None,
    ) -> str:
        """Text-only call: image_bytes argument is accepted to satisfy the
        Protocol but is NEVER forwarded to DeepSeek.  The sanitized OCR text
        is already embedded in `prompt` by `suggest_vision_autofill`; we pass
        `image_bytes=None` to the provider so it enforces the egress rule.
        """
        provider = get_provider_client("deepseek")
        self._captured_prompt = prompt  # store for test introspection only
        # image_bytes=None enforces the DeepSeekProvider hard-reject on pixels
        kwargs: dict[str, object] = {
            "prompt": prompt,
            "image_bytes": None,
            "image_mime_type": None,
            "timeout_ms": timeout_ms,
            "mode": mode,
            "model": model,
            "model_path": model_path,
            "url": url,
        }
        if api_key is not None:
            kwargs["api_key"] = api_key
        return provider.generate(**kwargs)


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

    # Injected clients keep a single-attempt path so unit tests stay deterministic.
    if client is not None:
        provider_name = _resolve_vision_provider(settings)
        return _run_vision_attempt(
            request,
            client=client,
            settings=settings,
            attempt=_VisionAttempt(
                provider=provider_name,
                model=_resolve_vision_model(settings),
                url=_resolve_vision_url(settings),
                model_path=_resolve_vision_model_path(settings),
            ),
            use_key_pool=False,
        )

    last_failure: VisionSuggestionResult | None = None
    for attempt in _build_vision_provider_chain(settings):
        # --- M3.4 Option A: OCR-to-DeepSeek text path ---
        # When provider=deepseek, the hosted path requires sanitized OCR text.
        if attempt.provider == "deepseek" and not request.ocr_text:
            _log_result(
                mode=mode,
                source="fallback",
                reason="fallback_ocr_empty",
                latency_ms=None,
            )
            last_failure = _result(
                ok=False,
                category="",
                description="",
                source="fallback",
                reason="fallback_ocr_empty",
                latency_ms=None,
            )
            # Do not chain further from an empty-OCR DeepSeek primary; other
            # providers would use pixel prompts and may be unintended.
            if attempt.provider == _resolve_vision_provider(settings):
                return last_failure
            continue

        result = _run_vision_attempt(
            request,
            client=_select_client(attempt.provider),
            settings=settings,
            attempt=attempt,
            use_key_pool=True,
        )
        if result["ok"]:
            return result
        last_failure = result

    return last_failure or _result(
        ok=False,
        category="",
        description="",
        source="fallback",
        reason="fallback_ai_error",
        latency_ms=None,
    )


def _run_vision_attempt(
    request: VisionSuggestionRequest,
    *,
    client: VisionAIClient,
    settings: VisionSettings,
    attempt: _VisionAttempt,
    use_key_pool: bool,
) -> VisionSuggestionResult:
    mode = settings.local_ai_mode

    if attempt.provider == "deepseek":
        prompt = _build_deepseek_prompt(
            locale=request.locale,
            category_candidates=DEFAULT_CATEGORY_CANDIDATES,
            ocr_text=request.ocr_text,
        )
    else:
        prompt = _build_prompt(
            locale=request.locale,
            category_candidates=DEFAULT_CATEGORY_CANDIDATES,
        )

    started = time.perf_counter()

    try:
        def _invoke(api_key: str | None) -> str:
            kwargs: dict[str, object] = {
                "prompt": prompt,
                "image_bytes": request.image_bytes,
                "image_mime_type": request.image_mime_type,
                "timeout_ms": _resolve_vision_timeout_ms(settings, attempt.provider),
                "mode": mode,
                "model": attempt.model,
                "model_path": attempt.model_path,
                "url": attempt.url,
            }
            if api_key is not None:
                kwargs["api_key"] = api_key
            return client.generate_vision_output(**kwargs)

        raw_output = (
            run_with_provider_key_pool(
                settings=settings,
                provider=attempt.provider,
                invoke=_invoke,
            )
            if use_key_pool
            else _invoke(None)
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
            extra={
                "mode": mode,
                "latency_ms": latency_ms,
                "vision_provider": attempt.provider,
            },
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

    contract_ok, category, description, location_text, event_time_start, event_time_end, assistant_hint, missing_fields = _extract_fields(parsed["payload"])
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
        location_text=location_text,
        event_time_start=event_time_start,
        event_time_end=event_time_end,
        assistant_hint=assistant_hint,
        missing_fields=missing_fields,
    )


def _build_vision_provider_chain(settings: VisionSettings) -> list[_VisionAttempt]:
    """Build primary → configured hosted fallback → final local ollama chain.

    Local final fallback is only appended when a hosted pixel provider
    (glm/gemini) is already on the chain, so pure-local and unknown-provider
    paths keep prior fail-closed behavior.
    """
    primary = _VisionAttempt(
        provider=_resolve_vision_provider(settings),
        model=_resolve_vision_model(settings),
        url=_resolve_vision_url(settings),
        model_path=_resolve_vision_model_path(settings),
    )
    chain: list[_VisionAttempt] = [primary]
    used = {primary.provider}

    fallback_provider = getattr(settings, "ai_vision_fallback_provider", None)
    if isinstance(fallback_provider, str) and fallback_provider.strip():
        fb_provider = fallback_provider.strip().lower()
        if fb_provider not in used:
            fb_model = getattr(settings, "ai_vision_fallback_model", None)
            fb_url = getattr(settings, "ai_vision_fallback_url", None)
            chain.append(
                _VisionAttempt(
                    provider=fb_provider,
                    model=(
                        str(fb_model).strip()
                        if isinstance(fb_model, str) and fb_model.strip()
                        else getattr(settings, "local_ai_model", "gemma3:4b")
                    ),
                    url=(
                        str(fb_url).strip()
                        if isinstance(fb_url, str) and fb_url.strip()
                        else getattr(settings, "local_ai_url", "http://localhost:11434")
                    ),
                    model_path=None,
                )
            )
            used.add(fb_provider)

    if any(provider in HOSTED_PIXEL_VISION_PROVIDERS for provider in used):
        local_provider = (getattr(settings, "local_ai_provider", None) or "ollama").strip().lower()
        if local_provider and local_provider not in used:
            if local_provider not in HOSTED_PIXEL_VISION_PROVIDERS and local_provider != "deepseek":
                chain.append(
                    _VisionAttempt(
                        provider=local_provider,
                        model=getattr(settings, "local_ai_model", "gemma3:4b"),
                        url=getattr(settings, "local_ai_url", "http://localhost:11434"),
                        model_path=getattr(settings, "local_ai_model_path", None),
                    )
                )

    return chain


ALLOWED_VISION_KEYS: frozenset[str] = frozenset({
    "category",
    "description",
    "location_text",
    "event_time_start",
    "event_time_end",
    "assistant_hint",
    "missing_fields",
})

BLOCKED_VISION_KEYS: frozenset[str] = frozenset({
    "private_identifying_info",
    "private_info",
    "proof",
    "identity",
    "phone",
    "email",
    "mssv",
    "student_id",
})


def _extract_fields(
    payload: dict[str, object],
) -> tuple[bool, str, str, str, str, str, str, list[str]]:
    """Extract fields from the vision AI JSON payload.

    Returns: (ok, category, description, location_text, event_time_start,
              event_time_end, assistant_hint, missing_fields)
    """
    # Reject payloads containing blocked keys
    for key in payload:
        key_lower = key.lower().replace("-", "_")
        if key_lower in BLOCKED_VISION_KEYS:
            return False, "", "", "", "", "", "", []

    # Check that at least category or description is present (minimum contract)
    payload_set = set(payload.keys())
    if not payload_set & {"category", "description"}:
        return False, "", "", "", "", "", "", []

    # Silently ignore unknown keys, only extract known ones
    raw_category = payload.get("category")
    raw_description = payload.get("description")
    raw_location = payload.get("location_text")
    raw_time_start = payload.get("event_time_start")
    raw_time_end = payload.get("event_time_end")
    raw_hint = payload.get("assistant_hint")
    raw_missing = payload.get("missing_fields")

    category = _validate_category(raw_category)
    description = _sanitize_description(raw_description)
    location_text = _validate_vision_string(raw_location)
    event_time_start = _validate_vision_string(raw_time_start)
    event_time_end = _validate_vision_string(raw_time_end)

    # assistant_hint from AI or compute from missing fields
    assistant_hint = _validate_vision_string(raw_hint)
    ai_missing = _validate_vision_missing(raw_missing)

    # Compute missing_fields from actual empty values
    computed_missing = _compute_vision_missing(
        category=category,
        description=description,
        location_text=location_text,
        event_time_start=event_time_start,
        event_time_end=event_time_end,
        ai_missing=ai_missing,
    )

    # Compute hint if AI didn't provide one
    if not assistant_hint and computed_missing:
        assistant_hint = _compute_vision_hint(computed_missing)

    return True, category, description, location_text, event_time_start, event_time_end, assistant_hint, computed_missing


def _validate_vision_string(raw: object) -> str:
    """Return a cleaned string or empty string (no PII)."""
    if not isinstance(raw, str):
        return ""
    stripped = raw.strip()
    if contains_raw_pii(stripped):
        return ""
    return stripped


def _validate_vision_missing(raw: object) -> list[str]:
    """Validate missing_fields is a list of known field names."""
    if not isinstance(raw, list):
        return []
    valid: list[str] = []
    for item in raw:
        if isinstance(item, str) and item.strip() and item.strip() in ALLOWED_VISION_KEYS:
            valid.append(item.strip())
    return valid


def _compute_vision_missing(
    *,
    category: str,
    description: str,
    location_text: str,
    event_time_start: str,
    event_time_end: str,
    ai_missing: list[str],
) -> list[str]:
    """Compute missing_fields from actual empty values plus AI input."""
    result: list[str] = []
    if not category:
        result.append("category")
    if not description:
        result.append("description")
    if not location_text:
        result.append("location_text")
    if not event_time_start:
        result.append("event_time_start")
    if not event_time_end:
        result.append("event_time_end")
    for field in ai_missing:
        if field not in result:
            result.append(field)
    return result


def _compute_vision_hint(missing_fields: list[str]) -> str:
    """Generate assistant hint based on what's missing."""
    hints: list[str] = []
    if "location_text" in missing_fields:
        hints.append("Bạn có thể thêm địa điểm để dễ tìm kiếm hơn.")
    if "event_time_start" in missing_fields or "event_time_end" in missing_fields:
        hints.append("Bạn có thể thêm thời gian để dễ tìm kiếm hơn.")
    if "category" in missing_fields or "description" in missing_fields:
        if not hints:
            hints.append("Bạn có thể mô tả chi tiết hơn về vật phẩm.")
    if not hints:
        hints.append("Hãy thêm ảnh để tăng khả năng tìm thấy.")
    return " ".join(hints)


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


def _resolve_vision_timeout_ms(settings: VisionSettings, provider: str) -> int:
    if provider in HOSTED_PIXEL_VISION_PROVIDERS or provider == "deepseek":
        return int(getattr(settings, "ai_hosted_timeout_ms", 20000))
    return int(getattr(settings, "local_ai_timeout_ms", 60000))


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
        "Output exactly one JSON object with only these allowed keys:\n"
        '  "category", "description", "location_text", "event_time_start",\n'
        '  "event_time_end", "assistant_hint", "missing_fields"\n'
        "\n"
        "Rules:\n"
        '- "category" must be one of: ' + ", ".join(category_candidates) + "\n"
        '- "description" is a short factual summary of the item (no personal details).\n'
        '- "location_text" is where the item was lost/found (only if clearly visible; otherwise empty string).\n'
        '- "event_time_start" is when the event happened in ISO-8601 format (only if clearly visible; otherwise empty string).\n'
        '- "event_time_end" is optional end time (only if clearly visible; otherwise empty string).\n'
        '- "assistant_hint" is a short Vietnamese suggestion to the user (e.g., "Bạn có thể thêm thông tin thời gian").\n'
        '- "missing_fields" is a JSON array of field names the user should provide (e.g., ["location_text"]).\n'
        "\n"
        "Do not guess. If a field is uncertain, output empty string or empty array.\n"
        "Never include identity details (phone, MSSV, email, student_id).\n"
        f"Locale: {locale}\n"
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
        "Output exactly one JSON object with only these allowed keys:\n"
        '  "category", "description", "location_text", "event_time_start",\n'
        '  "event_time_end", "assistant_hint", "missing_fields"\n'
        "\n"
        "Rules:\n"
        '- "category" must be one of: ' + ", ".join(category_candidates) + "\n"
        '- "description" is a short factual summary of the item (no personal details).\n'
        '- "location_text" is where the item was lost/found (only if clearly stated; otherwise empty string).\n'
        '- "event_time_start" is when the event happened in ISO-8601 format (only if clearly stated; otherwise empty string).\n'
        '- "event_time_end" is optional end time (only if clearly stated; otherwise empty string).\n'
        '- "assistant_hint" is a short Vietnamese suggestion to the user.\n'
        '- "missing_fields" is a JSON array of field names the user should provide.\n'
        "\n"
        "Do not guess. If a field is uncertain, output empty string or empty array.\n"
        "Never include identity details (phone, MSSV, email, student_id).\n"
        f"Locale: {locale}\n"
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
    location_text: str = "",
    event_time_start: str = "",
    event_time_end: str = "",
    assistant_hint: str = "",
    missing_fields: list[str] | None = None,
) -> VisionSuggestionResult:
    return {
        "ok": ok,
        "category": category,
        "description": description,
        "source": source,
        "reason": reason,
        "latency_ms": latency_ms,
        "location_text": location_text,
        "event_time_start": event_time_start,
        "event_time_end": event_time_end,
        "assistant_hint": assistant_hint,
        "missing_fields": missing_fields or [],
    }
