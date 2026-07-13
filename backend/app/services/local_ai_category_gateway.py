from __future__ import annotations

import logging
import time
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final, Literal, Protocol, TypedDict

import httpx

from app.core.config import Settings, get_settings
from app.models.enums import PostCategory, enum_values
from app.services.ai_key_pool import run_with_provider_key_pool
from app.services.ai_provider import get_provider_client
from app.services.category_output_parser import parse_category_output, parse_json_object_output
from app.services.sanitizer import contains_raw_pii, sanitize_text


logger = logging.getLogger(__name__)

LocalAISource = Literal["ai", "fallback", "disabled"]
LocalAIMode = Literal["disabled", "local_demo", "internal_server"]
DEFAULT_CATEGORY_CANDIDATES = tuple(enum_values(PostCategory))


class CategorySuggestionResult(TypedDict):
    ok: bool
    category: str | None
    source: LocalAISource
    reason: str
    latency_ms: int | None


@dataclass(frozen=True)
class CategorySuggestionRequest:
    sanitized_text: str
    locale: str = "vi"
    category_candidates: tuple[str, ...] | None = None


class CategoryAIClient(Protocol):
    def generate_category_output(
        self,
        *,
        prompt: str,
        timeout_ms: int,
        mode: LocalAIMode,
        model: str,
        model_path: str | None,
        url: str,
        api_key: str | None = None,
    ) -> str:
        """Return raw model output for the category contract."""


class HttpLocalAICategoryClient:
    """Default `CategoryAIClient`: delegates to the configured `ProviderClient`."""

    def __init__(self, provider_name: str = "ollama") -> None:
        self._provider_name = provider_name

    def generate_category_output(
        self,
        *,
        prompt: str,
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
            "timeout_ms": timeout_ms,
            "mode": mode,
            "model": model,
            "model_path": model_path,
            "url": url,
        }
        if api_key is not None:
            kwargs["api_key"] = api_key
        return provider.generate(**kwargs)


def suggest_category_ai(
    request: CategorySuggestionRequest,
    *,
    client: CategoryAIClient | None = None,
    settings: Settings | None = None,
) -> CategorySuggestionResult:
    cfg = settings or get_settings()
    mode = cfg.local_ai_mode

    if not cfg.use_local_ai or mode == "disabled":
        return _result(
            ok=False,
            category=None,
            source="disabled",
            reason="disabled",
            latency_ms=None,
        )

    if contains_raw_pii(request.sanitized_text):
        logger.warning(
            "Local AI category request rejected by raw-PII guard.",
            extra={"mode": mode, "input_length": len(request.sanitized_text)},
        )
        return _result(
            ok=False,
            category=None,
            source="fallback",
            reason="fallback_pii_detected",
            latency_ms=None,
        )

    category_candidates = _normalize_candidates(request.category_candidates)
    prompt = _build_prompt(
        sanitized_text=request.sanitized_text,
        locale=request.locale,
        category_candidates=category_candidates,
    )
    last_failure: CategorySuggestionResult | None = None
    attempts = _build_text_provider_chain(cfg) if client is None else [_primary_text_attempt(cfg)]
    for attempt in attempts:
        ai_client = client or HttpLocalAICategoryClient(provider_name=attempt.provider)
        started = time.perf_counter()
        try:
            raw_output = _generate_text_output(
                ai_client=ai_client,
                prompt=prompt,
                settings=cfg,
                attempt=attempt,
                use_key_pool=client is None,
            )
        except (TimeoutError, httpx.TimeoutException):
            latency_ms = _elapsed_ms(started)
            last_failure = _result(ok=False, category=None, source="fallback", reason="fallback_timeout", latency_ms=latency_ms)
            continue
        except Exception:
            latency_ms = _elapsed_ms(started)
            logger.exception("Text AI category request failed.", extra={"mode": mode, "latency_ms": latency_ms, "text_provider": attempt.provider})
            last_failure = _result(ok=False, category=None, source="fallback", reason="fallback_ai_error", latency_ms=latency_ms)
            continue

        latency_ms = _elapsed_ms(started)
        parsed = parse_category_output(raw_output)
        if not parsed["ok"]:
            last_failure = _result(ok=False, category=None, source="fallback", reason=_map_parser_reason(parsed["reason"]), latency_ms=latency_ms)
            continue
        category = parsed["category"]
        if category not in category_candidates:
            last_failure = _result(ok=False, category=None, source="fallback", reason="fallback_unknown_category", latency_ms=latency_ms)
            continue
        _log_result(mode=mode, source="ai", reason="ok", latency_ms=latency_ms)
        return _result(ok=True, category=category, source="ai", reason="ok", latency_ms=latency_ms)

    assert last_failure is not None
    _log_result(mode=mode, source="fallback", reason=last_failure["reason"], latency_ms=last_failure["latency_ms"])
    return last_failure


def _normalize_candidates(category_candidates: Sequence[str] | None) -> tuple[str, ...]:
    if not category_candidates:
        return DEFAULT_CATEGORY_CANDIDATES

    normalized: list[str] = []
    for candidate in category_candidates:
        if candidate in DEFAULT_CATEGORY_CANDIDATES and candidate not in normalized:
            normalized.append(candidate)
    if not normalized:
        return DEFAULT_CATEGORY_CANDIDATES
    return tuple(normalized)


def _resolve_text_provider(settings: Settings) -> str:
    return getattr(settings, "ai_text_provider", None) or getattr(settings, "local_ai_provider", "ollama")


def _resolve_text_model(settings: Settings) -> str:
    return getattr(settings, "ai_text_model", None) or getattr(settings, "local_ai_model", "gemma3:4b")


def _resolve_text_model_path(settings: Settings) -> str | None:
    ai_specific = getattr(settings, "ai_text_model_path", None)
    if ai_specific is not None:
        return ai_specific
    return getattr(settings, "local_ai_model_path", None)


def _resolve_text_url(settings: Settings) -> str:
    return getattr(settings, "ai_text_url", None) or getattr(
        settings, "local_ai_url", "http://localhost:11434"
    )


def _resolve_text_timeout_ms(settings: Settings, provider: str) -> int:
    if provider in {"deepseek", "gemini", "glm"}:
        return int(getattr(settings, "ai_hosted_timeout_ms", 20000))
    return int(getattr(settings, "local_ai_timeout_ms", 60000))


@dataclass(frozen=True)
class _TextAttempt:
    provider: str
    model: str
    model_path: str | None
    url: str


def _primary_text_attempt(settings: Settings) -> _TextAttempt:
    return _TextAttempt(
        provider=_resolve_text_provider(settings),
        model=_resolve_text_model(settings),
        model_path=_resolve_text_model_path(settings),
        url=_resolve_text_url(settings),
    )


def _build_text_provider_chain(settings: Settings) -> list[_TextAttempt]:
    """Use hosted text first, then the configured local provider once."""
    primary = _primary_text_attempt(settings)
    chain = [primary]
    local_provider = getattr(settings, "local_ai_provider", "ollama").strip().lower()
    if primary.provider != local_provider and primary.provider in {"deepseek", "gemini", "glm"}:
        chain.append(
            _TextAttempt(
                provider=local_provider,
                model=getattr(settings, "local_ai_model", "gemma3:4b"),
                model_path=getattr(settings, "local_ai_model_path", None),
                url=getattr(settings, "local_ai_url", "http://localhost:11434"),
            )
        )
    return chain


def _generate_text_output(
    *,
    ai_client: CategoryAIClient,
    prompt: str,
    settings: Settings,
    attempt: _TextAttempt,
    use_key_pool: bool,
) -> str:
    def _invoke(api_key: str | None) -> str:
        kwargs: dict[str, object] = {
            "prompt": prompt,
            "timeout_ms": _resolve_text_timeout_ms(settings, attempt.provider),
            "mode": settings.local_ai_mode,
            "model": attempt.model,
            "model_path": attempt.model_path,
            "url": attempt.url,
        }
        if api_key is not None:
            kwargs["api_key"] = api_key
        return ai_client.generate_category_output(**kwargs)

    if not use_key_pool:
        return _invoke(None)
    return run_with_provider_key_pool(settings=settings, provider=attempt.provider, invoke=_invoke)


def _build_prompt(
    *,
    sanitized_text: str,
    locale: str,
    category_candidates: Sequence[str],
) -> str:
    return (
        "You are classifying sanitized campus lost-and-found text into exactly one category.\n"
        "Output exactly one JSON object with exactly one key named \"category\".\n"
        f"Allowed categories: {', '.join(category_candidates)}\n"
        f"Locale: {locale}\n"
        "Do not include prose, markdown, wrapper text, or additional keys.\n"
        "Text:\n"
        f"{sanitized_text}"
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
    source: LocalAISource,
    reason: str,
    latency_ms: int | None,
) -> None:
    logger.info(
        "Local AI category contract result.",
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
    category: str | None,
    source: LocalAISource,
    reason: str,
    latency_ms: int | None,
) -> CategorySuggestionResult:
    return {
        "ok": ok,
        "category": category,
        "source": source,
        "reason": reason,
        "latency_ms": latency_ms,
    }


# ---------------------------------------------------------------------------
# Stage B — expanded text autofill (category + description + location/time/hint)
# ---------------------------------------------------------------------------

ALLOWED_AUTOFILL_KEYS: Final[frozenset[str]] = frozenset({
    "category",
    "description",
    "location_text",
    "event_time_start",
    "event_time_end",
    "assistant_hint",
    "missing_fields",
})

BLOCKED_AUTOFILL_KEYS: Final[frozenset[str]] = frozenset({
    "private_identifying_info",
    "private_info",
    "proof",
    "identity",
    "phone",
    "email",
    "mssv",
    "student_id",
})


class TextSuggestionResult(TypedDict):
    ok: bool
    category: str
    description: str
    location_text: str
    event_time_start: str
    event_time_end: str
    assistant_hint: str
    missing_fields: list[str]
    source: LocalAISource
    reason: str
    latency_ms: int | None


def suggest_text_autofill(
    request: CategorySuggestionRequest,
    *,
    client: CategoryAIClient | None = None,
    settings: Settings | None = None,
) -> TextSuggestionResult:
    """Expanded text suggestion that extracts all structured draft fields.

    Preserves the same fail-closed / PII-guard / timeout pattern as
    ``suggest_category_ai`` but uses a wider prompt that asks the model for
    category, description, location_text, event_time_start, event_time_end,
    assistant_hint, and missing_fields.

    The category and expanded-autofill paths share the same bounded hosted →
    local fallback policy.
    """
    cfg = settings or get_settings()
    mode = cfg.local_ai_mode

    if not cfg.use_local_ai or mode == "disabled":
        return _text_autofill_result(
            ok=False, category="", description="",
            location_text="", event_time_start="", event_time_end="",
            assistant_hint="", missing_fields=[],
            source="disabled", reason="disabled", latency_ms=None,
        )

    if contains_raw_pii(request.sanitized_text):
        logger.warning(
            "Text AI autofill request rejected by raw-PII guard.",
            extra={"mode": mode, "input_length": len(request.sanitized_text)},
        )
        return _text_autofill_result(
            ok=False, category="", description="",
            location_text="", event_time_start="", event_time_end="",
            assistant_hint="", missing_fields=[],
            source="fallback", reason="fallback_pii_detected", latency_ms=None,
        )

    category_candidates = _normalize_candidates(request.category_candidates)
    prompt = _build_autofill_prompt(
        sanitized_text=request.sanitized_text,
        locale=request.locale,
        category_candidates=category_candidates,
    )
    last_failure: TextSuggestionResult | None = None
    attempts = _build_text_provider_chain(cfg) if client is None else [_primary_text_attempt(cfg)]
    for attempt in attempts:
        ai_client = client or HttpLocalAICategoryClient(provider_name=attempt.provider)
        started = time.perf_counter()
        try:
            raw_output = _generate_text_output(
                ai_client=ai_client,
                prompt=prompt,
                settings=cfg,
                attempt=attempt,
                use_key_pool=client is None,
            )
        except (TimeoutError, httpx.TimeoutException):
            last_failure = _text_autofill_fallback(_elapsed_ms(started), "fallback_timeout")
            continue
        except Exception:
            latency_ms = _elapsed_ms(started)
            logger.exception(
                "Text AI autofill request failed.",
                extra={"mode": mode, "latency_ms": latency_ms, "text_provider": attempt.provider},
            )
            last_failure = _text_autofill_fallback(latency_ms, "fallback_ai_error")
            continue

        latency_ms = _elapsed_ms(started)
        parsed = parse_json_object_output(raw_output)
        if not parsed["ok"] or parsed["payload"] is None:
            last_failure = _text_autofill_fallback(latency_ms, _map_parser_reason(parsed["reason"]))
            continue
        extracted = _extract_autofill_fields(parsed["payload"])
        if not extracted["ok"]:
            last_failure = _text_autofill_fallback(latency_ms, extracted["reason"])
            continue

        _log_result(mode=mode, source="ai", reason="ok", latency_ms=latency_ms)
        return _text_autofill_result(
            ok=True,
            category=extracted["category"],
            description=extracted["description"],
            location_text=extracted["location_text"],
            event_time_start=extracted["event_time_start"],
            event_time_end=extracted["event_time_end"],
            assistant_hint=extracted["assistant_hint"],
            missing_fields=extracted["missing_fields"],
            source="ai",
            reason="ok",
            latency_ms=latency_ms,
        )

    assert last_failure is not None
    _log_result(mode=mode, source="fallback", reason=last_failure["reason"], latency_ms=last_failure["latency_ms"])
    return last_failure


def _build_autofill_prompt(
    *,
    sanitized_text: str,
    locale: str,
    category_candidates: Sequence[str],
) -> str:
    """Expanded prompt for the structured autofill text path."""
    return (
        "You are filling a campus lost-and-found draft from a user's natural-language description.\n"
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
        '- "assistant_hint" is a short Vietnamese or English suggestion to the user (e.g., "Bạn có thể thêm ảnh để tìm nhanh hơn").\n'
        '- "missing_fields" is a JSON array of field names that the user should provide (e.g., ["location_text", "event_time_start"]).\n'
        "\n"
        "Do not guess. If a field is uncertain, output empty string or empty array.\n"
        "Never include identity details (phone, MSSV, email, student_id).\n"
        f"Locale: {locale}\n"
        "\n"
        "Text:\n"
        f"{sanitized_text}\n"
    )


def _extract_autofill_fields(payload: dict[str, object]) -> dict[str, object]:
    """Extract and validate expanded autofill fields from AI JSON output.

    Returns a dict with keys: ok, reason, category, description, location_text,
    event_time_start, event_time_end, assistant_hint, missing_fields.
    """
    # Reject payloads that contain blocked keys
    for key in payload:
        key_lower = key.lower().replace("-", "_")
        if key_lower in BLOCKED_AUTOFILL_KEYS:
            return {"ok": False, "reason": "blocked_key_detected",
                    "category": "", "description": "",
                    "location_text": "", "event_time_start": "", "event_time_end": "",
                    "assistant_hint": "", "missing_fields": []}

    category = _validate_autofill_string(payload.get("category", ""))
    description = _validate_autofill_description(payload.get("description", ""))
    location_text = _validate_autofill_string(payload.get("location_text", ""))
    event_time_start = _validate_autofill_string(payload.get("event_time_start", ""))
    event_time_end = _validate_autofill_string(payload.get("event_time_end", ""))
    assistant_hint = _validate_autofill_string(payload.get("assistant_hint", ""))
    missing_fields_raw = payload.get("missing_fields", [])
    missing_fields = _validate_missing_fields(missing_fields_raw)

    # Compute missing_fields from actual empty values
    computed_missing = _compute_missing_fields(
        category=category,
        description=description,
        location_text=location_text,
        event_time_start=event_time_start,
        event_time_end=event_time_end,
        ai_missing=missing_fields,
    )

    # Compute assistant_hint if AI didn't provide one
    if not assistant_hint and computed_missing:
        assistant_hint = _compute_assistant_hint(computed_missing)

    return {
        "ok": True,
        "reason": "ok",
        "category": category,
        "description": description,
        "location_text": location_text,
        "event_time_start": event_time_start,
        "event_time_end": event_time_end,
        "assistant_hint": assistant_hint,
        "missing_fields": computed_missing,
    }


def _validate_autofill_string(raw: object) -> str:
    """Return a cleaned string or empty string."""
    if not isinstance(raw, str):
        return ""
    stripped = raw.strip()
    if contains_raw_pii(stripped):
        return ""
    return stripped


def _validate_autofill_description(raw: object) -> str:
    """Sanitize description field (strips PII, same pattern as vision gateway)."""
    if not isinstance(raw, str):
        return ""
    stripped = raw.strip()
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


def _validate_missing_fields(raw: object) -> list[str]:
    """Validate missing_fields value is a list of non-empty strings."""
    if not isinstance(raw, list):
        return []
    valid: list[str] = []
    known = ALLOWED_AUTOFILL_KEYS
    for item in raw:
        if isinstance(item, str) and item.strip() and item in known:
            valid.append(item.strip())
    return valid


def _compute_missing_fields(
    *,
    category: str,
    description: str,
    location_text: str,
    event_time_start: str,
    event_time_end: str,
    ai_missing: list[str],
) -> list[str]:
    """Compute the final missing_fields list.

    Merges the AI's opinion with actual empty values in the extracted fields.
    """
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
    # Also include any AI-suggested missing fields that are valid
    for field in ai_missing:
        if field not in result and field in ALLOWED_AUTOFILL_KEYS:
            result.append(field)
    return result


def _compute_assistant_hint(missing_fields: list[str]) -> str:
    """Generate a helpful assistant hint based on missing fields."""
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


def _text_autofill_result(
    *,
    ok: bool,
    category: str,
    description: str,
    location_text: str,
    event_time_start: str,
    event_time_end: str,
    assistant_hint: str,
    missing_fields: list[str],
    source: LocalAISource,
    reason: str,
    latency_ms: int | None,
) -> TextSuggestionResult:
    return {
        "ok": ok,
        "category": category,
        "description": description,
        "location_text": location_text,
        "event_time_start": event_time_start,
        "event_time_end": event_time_end,
        "assistant_hint": assistant_hint,
        "missing_fields": missing_fields,
        "source": source,
        "reason": reason,
        "latency_ms": latency_ms,
    }


def _text_autofill_fallback(
    latency_ms: int | None,
    reason: str,
) -> TextSuggestionResult:
    """Return a fallback result with all expanded fields set to empty defaults."""
    return _text_autofill_result(
        ok=False,
        category="",
        description="",
        location_text="",
        event_time_start="",
        event_time_end="",
        assistant_hint="",
        missing_fields=[],
        source="fallback",
        reason=reason,
        latency_ms=latency_ms,
    )
