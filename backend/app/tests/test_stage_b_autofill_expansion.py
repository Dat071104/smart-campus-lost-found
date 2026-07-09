"""Stage B — expanded autofill contract tests.

Tests that text and vision AI suggestions can optionally return location_text,
event_time_start, event_time_end, assistant_hint, and missing_fields while
preserving backward compatibility for category/description-only payloads.
"""
from __future__ import annotations

import io
import logging
from types import SimpleNamespace

import httpx
import pytest

from app.schemas.text_ai import TextSuggestionResponse
from app.schemas.vision import VisionSuggestionResponse
from app.services.local_ai_category_gateway import (
    CategorySuggestionRequest,
    suggest_text_autofill,
)
from app.services.vision_gateway import (
    VisionSuggestionRequest,
    _build_prompt,
    _extract_fields,
    suggest_vision_autofill,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


class FakeClient:
    def __init__(self, response: str | None = None, error: Exception | None = None) -> None:
        self.response = response
        self.error = error
        self.calls = 0

    def generate_category_output(self, **_kwargs) -> str:
        self.calls += 1
        if self.error is not None:
            raise self.error
        assert self.response is not None
        return self.response


class FakeVisionClient:
    def __init__(self, response: str | None = None, error: Exception | None = None) -> None:
        self.response = response
        self.error = error
        self.calls = 0

    def generate_vision_output(self, *, prompt: str, image_bytes: bytes, **_kwargs) -> str:
        self.calls += 1
        if self.error is not None:
            raise self.error
        assert self.response is not None
        return self.response


def _settings(*, use_local_ai: bool = True, mode: str = "local_demo", provider: str = "ollama") -> SimpleNamespace:
    return SimpleNamespace(
        use_local_ai=use_local_ai,
        local_ai_mode=mode,
        local_ai_provider=provider,
        local_ai_model="gemma3:4b",
        local_ai_timeout_ms=12000,
        local_ai_model_path=None,
        local_ai_url="http://localhost:11434",
        ai_text_provider=None,
        ai_text_model=None,
        ai_text_model_path=None,
        ai_text_url=None,
        ai_vision_provider=None,
        ai_vision_model=None,
        ai_vision_model_path=None,
        ai_vision_url=None,
    )


def _vision_settings(*, use_local_ai: bool = True, mode: str = "local_demo") -> SimpleNamespace:
    return SimpleNamespace(
        use_local_ai=use_local_ai,
        local_ai_mode=mode,
        local_ai_provider="ollama",
        local_ai_model="gemma3:4b",
        local_ai_timeout_ms=12000,
        local_ai_model_path=None,
        local_ai_url="http://localhost:11434",
        ai_vision_provider=None,
        ai_vision_model=None,
        ai_vision_model_path=None,
        ai_vision_url=None,
    )


# ===========================================================================
# 1. Text suggestion returns all expanded fields
# ===========================================================================


def test_text_autofill_returns_all_expanded_fields():
    """Full-text autofill can return category, description, location, time,
    assistant_hint, and missing_fields."""
    response_json = (
        '{"category":"wallet",'
        '"description":"Brown wallet found near library entrance at 5:30 PM",'
        '"location_text":"thư viện khu A",'
        '"event_time_start":"2026-07-09T17:30:00",'
        '"event_time_end":"",'
        '"assistant_hint":"Hãy thêm ảnh để tăng khả năng tìm thấy.",'
        '"missing_fields":["event_time_end"]}'
    )
    client = FakeClient(response=response_json)
    result = suggest_text_autofill(
        CategorySuggestionRequest(
            sanitized_text="Tôi mất một cái ví màu nâu lúc 17g30 ở thư viện khu A"
        ),
        client=client,
        settings=_settings(),
    )

    assert result["ok"] is True
    assert result["category"] == "wallet"
    assert "Brown wallet" in result["description"]
    assert result["location_text"] == "thư viện khu A"
    assert result["event_time_start"] == "2026-07-09T17:30:00"
    assert result["event_time_end"] == ""
    assert result["assistant_hint"] != ""
    assert isinstance(result["missing_fields"], list)
    assert result["source"] == "ai"
    assert result["reason"] == "ok"
    assert isinstance(result["latency_ms"], int)


def test_text_autofill_partial_fill_with_missing_fields():
    """Vague text returns partial fill, missing_fields, and assistant_hint."""
    response_json = (
        '{"category":"wallet",'
        '"description":"Ví",'
        '"location_text":"",'
        '"event_time_start":"",'
        '"event_time_end":"",'
        '"assistant_hint":"",'
        '"missing_fields":["location_text","event_time_start"]}'
    )
    client = FakeClient(response=response_json)
    result = suggest_text_autofill(
        CategorySuggestionRequest(sanitized_text="Tôi làm rơi ví"),
        client=client,
        settings=_settings(),
    )

    assert result["ok"] is True
    assert result["category"] == "wallet"
    assert result["location_text"] == ""
    assert result["event_time_start"] == ""
    # missing_fields should include location and time since both are empty
    assert "location_text" in result["missing_fields"]
    assert "event_time_start" in result["missing_fields"]
    # assistant_hint should be computed since AI didn't provide one
    assert result["assistant_hint"] != ""


def test_text_autofill_category_only_backward_compatible():
    """Category/description-only payload (old-style) still works."""
    response_json = '{"category":"wallet","description":"Brown wallet found"}'
    client = FakeClient(response=response_json)
    result = suggest_text_autofill(
        CategorySuggestionRequest(sanitized_text="Found a wallet"),
        client=client,
        settings=_settings(),
    )

    assert result["ok"] is True
    assert result["category"] == "wallet"
    assert result["description"] == "Brown wallet found"
    # Expanded fields should default to empty/[]
    assert result["location_text"] == ""
    assert result["event_time_start"] == ""
    assert result["event_time_end"] == ""
    assert isinstance(result["missing_fields"], list)


def test_text_autofill_blocks_private_keys():
    """Payload containing private_identifying_info must be rejected."""
    response_json = (
        '{"category":"student_card",'
        '"description":"Student card found",'
        '"private_identifying_info":"MSSV 2251120345"}'
    )
    client = FakeClient(response=response_json)
    result = suggest_text_autofill(
        CategorySuggestionRequest(sanitized_text="Found a student card"),
        client=client,
        settings=_settings(),
    )

    assert result["ok"] is False
    assert result["source"] == "fallback"
    assert result["reason"] == "blocked_key_detected"


def test_text_autofill_timeout_fails_closed():
    """Timeout should return fallback without crashing."""
    client = FakeClient(error=TimeoutError("timeout"))
    result = suggest_text_autofill(
        CategorySuggestionRequest(sanitized_text="Found a wallet near the library."),
        client=client,
        settings=_settings(),
    )

    assert result["ok"] is False
    assert result["source"] == "fallback"
    assert result["reason"] == "fallback_timeout"
    assert isinstance(result["latency_ms"], int)
    # Expanded fields should have safe defaults
    assert result["location_text"] == ""
    assert result["missing_fields"] == []


def test_text_autofill_httpx_timeout_fails_closed():
    """httpx timeout should return fallback without crashing."""
    client = FakeClient(error=httpx.TimeoutException("timeout"))
    result = suggest_text_autofill(
        CategorySuggestionRequest(sanitized_text="Found a wallet near the library."),
        client=client,
        settings=_settings(),
    )

    assert result["ok"] is False
    assert result["source"] == "fallback"
    assert result["reason"] == "fallback_timeout"


def test_text_autofill_generic_exception_fails_closed():
    """Generic exception should return fallback without crashing."""
    client = FakeClient(error=RuntimeError("server error"))
    result = suggest_text_autofill(
        CategorySuggestionRequest(sanitized_text="Found a wallet near the library."),
        client=client,
        settings=_settings(),
    )

    assert result["ok"] is False
    assert result["source"] == "fallback"
    assert result["reason"] == "fallback_ai_error"


def test_text_autofill_disabled_returns_disabled():
    """Mode 0 returns disabled without calling the provider."""
    client = FakeClient(response='{"category":"wallet"}')
    result = suggest_text_autofill(
        CategorySuggestionRequest(sanitized_text="Found a wallet."),
        client=client,
        settings=_settings(use_local_ai=False),
    )

    assert result["ok"] is False
    assert result["source"] == "disabled"
    assert result["reason"] == "disabled"
    assert client.calls == 0


def test_text_autofill_pii_guard():
    """Input with raw PII is rejected before reaching the provider."""
    client = FakeClient(response='{"category":"wallet"}')
    result = suggest_text_autofill(
        CategorySuggestionRequest(sanitized_text="Call 0938123432 about wallet"),
        client=client,
        settings=_settings(),
    )

    assert result["ok"] is False
    assert result["source"] == "fallback"
    assert result["reason"] == "fallback_pii_detected"
    assert client.calls == 0


# ===========================================================================
# 2. Vision suggestion returns expanded fields
# ===========================================================================


def test_vision_extract_fields_expanded():
    """_extract_fields accepts new optional keys alongside category/description."""
    payload = {
        "category": "wallet",
        "description": "Black wallet",
        "location_text": "thư viện khu A",
        "event_time_start": "2026-07-09T17:30:00",
        "event_time_end": "",
        "assistant_hint": "",
        "missing_fields": ["event_time_end"],
    }
    ok, cat, desc, loc, ts, te, hint, missing = _extract_fields(payload)
    assert ok is True
    assert cat == "wallet"
    assert desc == "Black wallet"
    assert loc == "thư viện khu A"
    assert ts == "2026-07-09T17:30:00"
    assert te == ""
    assert "event_time_end" in missing


def test_vision_extract_fields_category_description_only():
    """Old-style category/description-only payload remains backward-compatible."""
    payload = {"category": "wallet", "description": "Black wallet found"}
    ok, cat, desc, loc, ts, te, hint, missing = _extract_fields(payload)
    assert ok is True
    assert cat == "wallet"
    assert desc == "Black wallet found"
    assert loc == ""
    assert ts == ""
    assert te == ""
    # assistant_hint is auto-computed because location/time are empty
    assert hint != ""
    assert isinstance(missing, list)
    assert "location_text" in missing
    assert "event_time_start" in missing


def test_vision_extract_fields_no_category_description():
    """Payload missing both category and description is rejected."""
    payload = {"location_text": "library"}
    ok, cat, desc, loc, ts, te, hint, missing = _extract_fields(payload)
    assert ok is False


def test_vision_extract_fields_blocks_private_keys():
    """Payload with private_identifying_info is rejected."""
    payload = {
        "category": "student_card",
        "description": "Student card",
        "private_identifying_info": "MSSV 2251120345",
    }
    ok, cat, desc, loc, ts, te, hint, missing = _extract_fields(payload)
    assert ok is False


def test_vision_autofill_expanded_fields(monkeypatch):
    """Vision suggest_vision_autofill returns expanded fields when AI provides them."""
    monkeypatch.setattr(
        "app.services.vision_gateway.httpx.post",
        lambda *a, **k: SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {
                "response": (
                    '{"category":"wallet",'
                    '"description":"Black wallet found",'
                    '"location_text":"thư viện khu A",'
                    '"event_time_start":"2026-07-09T17:30:00",'
                    '"event_time_end":"",'
                    '"assistant_hint":"Hãy thêm ảnh.",'
                    '"missing_fields":["event_time_end"]}'
                )
            },
        ),
    )

    result = suggest_vision_autofill(
        VisionSuggestionRequest(image_bytes=b"abc123"),
        settings=_vision_settings(),
    )

    assert result["ok"] is True
    assert result["category"] == "wallet"
    assert result["description"] == "Black wallet found"
    assert result["location_text"] == "thư viện khu A"
    assert result["event_time_start"] == "2026-07-09T17:30:00"
    assert result["event_time_end"] == ""
    assert result["assistant_hint"] != ""
    assert isinstance(result["missing_fields"], list)


def test_vision_autofill_backward_compatible(monkeypatch):
    """Vision still works with category/description-only response."""
    monkeypatch.setattr(
        "app.services.vision_gateway.httpx.post",
        lambda *a, **k: SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {"response": '{"category":"wallet","description":"Black wallet"}'},
        ),
    )

    result = suggest_vision_autofill(
        VisionSuggestionRequest(image_bytes=b"abc123"),
        settings=_vision_settings(),
    )

    assert result["ok"] is True
    assert result["category"] == "wallet"
    assert result["description"] == "Black wallet"
    assert result["location_text"] == ""
    assert result["event_time_start"] == ""
    assert result["event_time_end"] == ""
    assert isinstance(result["missing_fields"], list)


def test_vision_autofill_timeout_fails_closed():
    """Vision autofill timeout returns fallback without 500."""
    result = suggest_vision_autofill(
        VisionSuggestionRequest(image_bytes=b"abc123"),
        client=FakeVisionClient(error=TimeoutError("timeout")),
        settings=_vision_settings(),
    )

    assert result["ok"] is False
    assert result["source"] == "fallback"
    assert result["reason"] == "fallback_timeout"


def test_vision_autofill_disabled_returns_disabled():
    """Mode 0 returns disabled without calling provider."""
    client = FakeVisionClient(response='{"category":"wallet","description":"Black wallet"}')
    result = suggest_vision_autofill(
        VisionSuggestionRequest(image_bytes=b"abc123"),
        client=client,
        settings=_vision_settings(use_local_ai=False),
    )

    assert result["ok"] is False
    assert result["source"] == "disabled"
    assert client.calls == 0


# ===========================================================================
# 3. Route-level response shape validation
# ===========================================================================


def test_text_suggestion_response_model_expanded_fields():
    """TextSuggestionResponse model accepts new optional fields."""
    resp = TextSuggestionResponse(
        ok=True,
        category="wallet",
        description="Brown wallet",
        source="ai",
        reason="ok",
        latency_ms=100,
        location_text="thư viện khu A",
        event_time_start="2026-07-09T17:30:00",
        event_time_end=None,
        assistant_hint="Hãy thêm ảnh.",
        missing_fields=["event_time_end"],
    )
    assert resp.location_text == "thư viện khu A"
    assert resp.event_time_start == "2026-07-09T17:30:00"
    assert resp.event_time_end is None
    assert resp.assistant_hint == "Hãy thêm ảnh."
    assert resp.missing_fields == ["event_time_end"]


def test_text_suggestion_response_model_backward_compatible():
    """TextSuggestionResponse model works without expanded fields."""
    resp = TextSuggestionResponse(
        ok=True,
        category="wallet",
        description="Brown wallet",
        source="ai",
        reason="ok",
        latency_ms=100,
    )
    assert resp.location_text is None
    assert resp.event_time_start is None
    assert resp.event_time_end is None
    assert resp.assistant_hint is None
    assert resp.missing_fields is None


def test_vision_suggestion_response_model_expanded_fields():
    """VisionSuggestionResponse model accepts new optional fields."""
    resp = VisionSuggestionResponse(
        ok=True,
        category="wallet",
        description="Brown wallet",
        source="ai",
        reason="ok",
        latency_ms=100,
        location_text="thư viện khu A",
        event_time_start="2026-07-09T17:30:00",
        event_time_end=None,
        assistant_hint="Hãy thêm ảnh.",
        missing_fields=["event_time_end"],
    )
    assert resp.location_text == "thư viện khu A"
    assert resp.event_time_start == "2026-07-09T17:30:00"
    assert resp.event_time_end is None
    assert resp.assistant_hint == "Hãy thêm ảnh."
    assert resp.missing_fields == ["event_time_end"]


def test_vision_suggestion_response_model_backward_compatible():
    """VisionSuggestionResponse model works without expanded fields."""
    resp = VisionSuggestionResponse(
        ok=True,
        category="wallet",
        description="Brown wallet",
        source="ai",
        reason="ok",
        latency_ms=100,
    )
    assert resp.location_text is None
    assert resp.event_time_start is None
    assert resp.event_time_end is None
    assert resp.assistant_hint is None
    assert resp.missing_fields is None


# ===========================================================================
# 4. Provider name safety
# ===========================================================================


def test_vision_prompt_does_not_leak_provider_name():
    """The vision prompt must not contain specific provider names."""
    prompt = _build_prompt(locale="vi", category_candidates=("wallet", "other"))
    prompt_lower = prompt.lower()
    for forbidden in ("deepseek", "gemini", "ollama", "gemma"):
        assert forbidden not in prompt_lower, f"Provider name '{forbidden}' leaked into prompt"


def test_expanded_fields_default_to_empty_on_fallback():
    """When suggest_text_autofill falls back, expanded fields are safe defaults."""
    client = FakeClient(error=TimeoutError("timeout"))
    result = suggest_text_autofill(
        CategorySuggestionRequest(sanitized_text="Found a wallet."),
        client=client,
        settings=_settings(),
    )

    assert result["ok"] is False
    # All expanded fields must be present with safe defaults
    assert result["location_text"] == ""
    assert result["event_time_start"] == ""
    assert result["event_time_end"] == ""
    assert result["assistant_hint"] == ""
    assert result["missing_fields"] == []
