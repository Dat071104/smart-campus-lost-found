from __future__ import annotations

import logging
import time
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal, Protocol, TypedDict

import httpx

from app.core.config import Settings, get_settings
from app.models.enums import PostCategory, enum_values
from app.services.ai_provider import get_provider_client
from app.services.category_output_parser import parse_category_output
from app.services.sanitizer import contains_raw_pii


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
    ) -> str:
        provider = get_provider_client(self._provider_name)
        return provider.generate(
            prompt=prompt,
            timeout_ms=timeout_ms,
            mode=mode,
            model=model,
            model_path=model_path,
            url=url,
        )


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
    provider_name = _resolve_text_provider(cfg)
    ai_client = client or HttpLocalAICategoryClient(provider_name=provider_name)
    started = time.perf_counter()

    try:
        raw_output = ai_client.generate_category_output(
            prompt=prompt,
            timeout_ms=_resolve_text_timeout_ms(cfg),
            mode=mode,
            model=_resolve_text_model(cfg),
            model_path=_resolve_text_model_path(cfg),
            url=_resolve_text_url(cfg),
        )
    except TimeoutError:
        latency_ms = _elapsed_ms(started)
        _log_result(mode=mode, source="fallback", reason="fallback_timeout", latency_ms=latency_ms)
        return _result(
            ok=False,
            category=None,
            source="fallback",
            reason="fallback_timeout",
            latency_ms=latency_ms,
        )
    except httpx.TimeoutException:
        latency_ms = _elapsed_ms(started)
        _log_result(mode=mode, source="fallback", reason="fallback_timeout", latency_ms=latency_ms)
        return _result(
            ok=False,
            category=None,
            source="fallback",
            reason="fallback_timeout",
            latency_ms=latency_ms,
        )
    except Exception:
        latency_ms = _elapsed_ms(started)
        logger.exception(
            "Local AI category request failed.",
            extra={"mode": mode, "latency_ms": latency_ms},
        )
        return _result(
            ok=False,
            category=None,
            source="fallback",
            reason="fallback_ai_error",
            latency_ms=latency_ms,
        )

    latency_ms = _elapsed_ms(started)
    parsed = parse_category_output(raw_output)
    if not parsed["ok"]:
        reason = _map_parser_reason(parsed["reason"])
        _log_result(mode=mode, source="fallback", reason=reason, latency_ms=latency_ms)
        return _result(
            ok=False,
            category=None,
            source="fallback",
            reason=reason,
            latency_ms=latency_ms,
        )

    category = parsed["category"]
    if category not in category_candidates:
        _log_result(mode=mode, source="fallback", reason="fallback_unknown_category", latency_ms=latency_ms)
        return _result(
            ok=False,
            category=None,
            source="fallback",
            reason="fallback_unknown_category",
            latency_ms=latency_ms,
        )

    _log_result(mode=mode, source="ai", reason="ok", latency_ms=latency_ms)
    return _result(
        ok=True,
        category=category,
        source="ai",
        reason="ok",
        latency_ms=latency_ms,
    )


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


def _resolve_text_timeout_ms(settings: Settings) -> int:
    return int(getattr(settings, "local_ai_timeout_ms", 12000))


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
