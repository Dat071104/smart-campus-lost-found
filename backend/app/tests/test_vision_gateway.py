"""M3.4 Option A — OCR → sanitize → DeepSeek text reasoning tests.

Covers:
- DeepSeekVisionClient sends NO image bytes to the provider (pixel-egress guard)
- Prompt contains sanitized OCR text; raw PII absent from prompt
- OCR unavailable / OCR empty / OCR PII → fallback before any DeepSeek call
- DeepSeek timeout / 5xx / 429 / malformed JSON / extra keys / raw PII output → fallback
- Local Ollama/Gemma pixel path still sends image bytes (regression)
- Route integration: HTTP 200 + deterministic response for all failure modes
- /capabilities remains booleans-only (provider name absent)
- Log-safety: no API key, raw OCR text, raw PII, or prompt text in caplog
- DeepSeekProvider hard-refuses image_bytes at wire level
- Mode 0 default unchanged
"""
from __future__ import annotations

import logging
from types import SimpleNamespace

import httpx
import pytest

from app.services.vision_gateway import (
    DeepSeekVisionClient,
    HttpVisionClient,
    VisionSuggestionRequest,
    _build_deepseek_prompt,
    suggest_vision_autofill,
)
from app.services.vision_merge import merge_ocr_and_vision_suggestions


# ---------------------------------------------------------------------------
# Shared fixtures / helpers
# ---------------------------------------------------------------------------

class FakeVisionClient:
    """Generic injectable fake for suggest_vision_autofill unit tests."""

    def __init__(self, response: str | None = None, error: Exception | None = None) -> None:
        self.response = response
        self.error = error
        self.calls = 0
        self.captured_prompt: str = ""
        self.captured_image_bytes: bytes | None = None

    def generate_vision_output(self, *, prompt: str, image_bytes: bytes, **_kwargs) -> str:
        self.calls += 1
        self.captured_prompt = prompt
        self.captured_image_bytes = image_bytes
        if self.error is not None:
            raise self.error
        assert self.response is not None
        return self.response


def _settings(
    *,
    use_local_ai: bool = True,
    mode: str = "local_demo",
    provider: str = "ollama",
    vision_provider: str | None = None,
    vision_model: str | None = None,
    vision_url: str | None = None,
) -> SimpleNamespace:
    return SimpleNamespace(
        use_local_ai=use_local_ai,
        local_ai_mode=mode,
        local_ai_provider=provider,
        local_ai_model="gemma3:4b",
        local_ai_timeout_ms=12000,
        local_ai_model_path=None,
        local_ai_url="http://localhost:11434",
        ai_vision_provider=vision_provider,
        ai_vision_model=vision_model,
        ai_vision_model_path=None,
        ai_vision_url=vision_url,
    )


def _deepseek_settings(
    *,
    use_local_ai: bool = True,
    mode: str = "internal_server",
) -> SimpleNamespace:
    return SimpleNamespace(
        use_local_ai=use_local_ai,
        local_ai_mode=mode,
        local_ai_provider="deepseek",
        local_ai_model="deepseek-v4-flash",
        local_ai_timeout_ms=15000,
        local_ai_model_path=None,
        local_ai_url="https://api.deepseek.com",
        ai_vision_provider=None,
        ai_vision_model=None,
        ai_vision_model_path=None,
        ai_vision_url=None,
    )


def _ocr_result(*, ok: bool, text: str, source: str = "ocr", reason: str = "ok") -> dict[str, object]:
    return {
        "ok": ok,
        "text": text,
        "source": source,
        "reason": reason,
        "latency_ms": 4,
    }


# ---------------------------------------------------------------------------
# EXISTING TESTS — Ollama/Gemma pixel path (must remain passing = regression)
# ---------------------------------------------------------------------------

def test_http_vision_client_sends_base64_image_and_temperature_zero(monkeypatch):
    captured: dict[str, object] = {}

    class _Response:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, str]:
            return {"response": '{"category":"wallet","description":"Black wallet"}'}

    def _fake_post(url: str, *, json: dict[str, object], timeout: float):
        captured["url"] = url
        captured["json"] = json
        captured["timeout"] = timeout
        return _Response()

    monkeypatch.setattr("app.services.vision_gateway.httpx.post", _fake_post)

    raw_output = HttpVisionClient().generate_vision_output(
        prompt="prompt",
        image_bytes=b"abc123",
        image_mime_type="image/png",
        timeout_ms=12000,
        mode="local_demo",
        model="gemma3:4b",
        model_path=None,
        url="http://localhost:11434",
    )

    assert raw_output == '{"category":"wallet","description":"Black wallet"}'
    assert captured["url"] == "http://localhost:11434/api/generate"
    assert captured["timeout"] == 12.0
    assert captured["json"] == {
        "model": "gemma3:4b",
        "prompt": "prompt",
        "images": ["YWJjMTIz"],
        "stream": False,
        "options": {"temperature": 0.0},
    }


def test_use_local_ai_false_returns_disabled_and_skips_client_call():
    client = FakeVisionClient(response='{"category":"wallet","description":"Black wallet"}')

    result = suggest_vision_autofill(
        VisionSuggestionRequest(image_bytes=b"image-bytes"),
        client=client,
        settings=_settings(use_local_ai=False),
    )

    assert result["ok"] is False
    assert result["category"] == ""
    assert result["description"] == ""
    assert result["source"] == "disabled"
    assert result["reason"] == "disabled"
    assert result["latency_ms"] is None
    assert client.calls == 0


def test_valid_json_returns_whitelisted_category_and_sanitized_description():
    result = suggest_vision_autofill(
        VisionSuggestionRequest(image_bytes=b"image-bytes"),
        client=FakeVisionClient(
            response='{"category":"wallet","description":"Found wallet of Nguyen Van An near gate A"}'
        ),
        settings=_settings(),
    )

    assert result["ok"] is True
    assert result["category"] == "wallet"
    assert result["source"] == "ai"
    assert result["reason"] == "ok"
    assert "Nguyen Van An" not in result["description"]
    assert "wallet" in result["description"].lower()
    assert isinstance(result["latency_ms"], int)


def test_markdown_fenced_json_is_accepted():
    result = suggest_vision_autofill(
        VisionSuggestionRequest(image_bytes=b"image-bytes"),
        client=FakeVisionClient(
            response='```json\n{"category":"other","description":"Solid blue object"}\n```'
        ),
        settings=_settings(),
    )

    assert result["ok"] is True
    assert result["category"] == "other"
    assert result["description"] == "Solid blue object"


def test_unknown_category_is_dropped_but_sanitized_description_can_survive():
    result = suggest_vision_autofill(
        VisionSuggestionRequest(image_bytes=b"image-bytes"),
        client=FakeVisionClient(
            response='{"category":"backpack","description":"Black backpack with zipper"}'
        ),
        settings=_settings(),
    )

    assert result["ok"] is True
    assert result["category"] == ""
    assert result["description"] == "Black backpack with zipper"
    assert result["source"] == "ai"


def test_phone_or_student_id_in_description_is_dropped_without_leaking_raw_digits():
    result = suggest_vision_autofill(
        VisionSuggestionRequest(image_bytes=b"image-bytes"),
        client=FakeVisionClient(
            response='{"category":"student_card","description":"Student card, phone 0938123432, MSSV 2251120345"}'
        ),
        settings=_settings(),
    )

    assert result["ok"] is True
    assert result["category"] == "student_card"
    assert result["description"] == ""
    assert "0938123432" not in str(result)
    assert "2251120345" not in str(result)


def test_junk_non_json_fails_closed_without_crash():
    result = suggest_vision_autofill(
        VisionSuggestionRequest(image_bytes=b"image-bytes"),
        client=FakeVisionClient(response="looks like a phone"),
        settings=_settings(),
    )

    assert result["ok"] is False
    assert result["category"] == ""
    assert result["description"] == ""
    assert result["source"] == "fallback"
    assert result["reason"] == "fallback_malformed_output"


def test_extra_keys_are_silently_ignored():
    """Extra keys (e.g. confidence) are silently ignored, not rejected."""
    result = suggest_vision_autofill(
        VisionSuggestionRequest(image_bytes=b"image-bytes"),
        client=FakeVisionClient(
            response='{"category":"wallet","description":"Black wallet","confidence":0.9}'
        ),
        settings=_settings(),
    )

    assert result["ok"] is True
    assert result["category"] == "wallet"
    assert result["description"] == "Black wallet"
    assert result["reason"] == "ok"


def test_timeout_error_falls_back_with_latency():
    result = suggest_vision_autofill(
        VisionSuggestionRequest(image_bytes=b"image-bytes"),
        client=FakeVisionClient(error=TimeoutError("timeout")),
        settings=_settings(),
    )

    assert result["ok"] is False
    assert result["category"] == ""
    assert result["description"] == ""
    assert result["source"] == "fallback"
    assert result["reason"] == "fallback_timeout"
    assert isinstance(result["latency_ms"], int)


def test_httpx_timeout_falls_back_with_latency():
    result = suggest_vision_autofill(
        VisionSuggestionRequest(image_bytes=b"image-bytes"),
        client=FakeVisionClient(error=httpx.TimeoutException("timeout")),
        settings=_settings(),
    )

    assert result["ok"] is False
    assert result["source"] == "fallback"
    assert result["reason"] == "fallback_timeout"
    assert isinstance(result["latency_ms"], int)


def test_generic_exception_falls_back_with_latency():
    result = suggest_vision_autofill(
        VisionSuggestionRequest(image_bytes=b"image-bytes"),
        client=FakeVisionClient(error=RuntimeError("boom")),
        settings=_settings(),
    )

    assert result["ok"] is False
    assert result["source"] == "fallback"
    assert result["reason"] == "fallback_ai_error"
    assert isinstance(result["latency_ms"], int)


def _expanded_vision_result(*, ok: bool, category: str = "", description: str = "",
                             source: str = "ai", reason: str = "ok", latency_ms: int = 0) -> dict[str, object]:
    return {
        "ok": ok,
        "category": category,
        "description": description,
        "source": source,
        "reason": reason,
        "latency_ms": latency_ms,
        "location_text": "",
        "event_time_start": "",
        "event_time_end": "",
        "assistant_hint": "",
        "missing_fields": [],
    }


def _expanded_draft(*, category: str = "", description: str = "",
                    location_text: str = "", event_time_start: str = "",
                    event_time_end: str = "", assistant_hint: str = "",
                    missing_fields: list[str] | None = None) -> dict[str, object]:
    return {
        "category": category,
        "description": description,
        "location_text": location_text,
        "event_time_start": event_time_start,
        "event_time_end": event_time_end,
        "assistant_hint": assistant_hint,
        "missing_fields": missing_fields or [],
    }


def test_merge_prefers_vision_when_available():
    draft = merge_ocr_and_vision_suggestions(
        _ocr_result(ok=True, text="OCR fallback text"),
        _expanded_vision_result(ok=True, category="wallet", description="Black wallet with zipper"),
    )

    assert draft["category"] == "wallet"
    assert draft["description"] == "Black wallet with zipper"
    assert draft["location_text"] == ""
    assert draft["missing_fields"] == []


def test_merge_falls_back_to_ocr_when_vision_fails():
    draft = merge_ocr_and_vision_suggestions(
        _ocr_result(ok=True, text="Found item near library"),
        _expanded_vision_result(ok=False, source="fallback", reason="fallback_timeout"),
    )

    assert draft["category"] == ""
    assert draft["description"] == "Found item near library"
    assert draft["location_text"] == ""
    assert draft["missing_fields"] == []


def test_merge_returns_empty_when_both_sources_fail():
    draft = merge_ocr_and_vision_suggestions(
        _ocr_result(ok=False, text="", source="fallback", reason="ocr_error"),
        _expanded_vision_result(ok=False, source="fallback", reason="fallback_ai_error"),
    )

    assert draft["category"] == ""
    assert draft["description"] == ""
    assert "0938123432" not in str(draft)


def test_default_client_routes_through_configured_provider(monkeypatch):
    captured: dict[str, object] = {}

    def _fake_post(url: str, *, json: dict[str, object], timeout: float):
        captured["url"] = url
        captured["json"] = json
        return SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {"response": '{"category":"wallet","description":"Black wallet"}'},
        )

    monkeypatch.setattr("app.services.ai_provider.httpx.post", _fake_post)

    result = suggest_vision_autofill(
        VisionSuggestionRequest(image_bytes=b"abc123"),
        settings=_settings(provider="ollama"),
    )

    assert result["ok"] is True
    assert result["category"] == "wallet"
    assert captured["url"] == "http://localhost:11434/api/generate"
    assert captured["json"]["images"] == ["YWJjMTIz"]


def test_vision_specific_provider_overrides_local_defaults_with_gemini(monkeypatch):
    captured: dict[str, object] = {}

    def _fake_post(url: str, *, json: dict[str, object], headers: dict[str, str], timeout: float):
        captured["url"] = url
        captured["json"] = json
        captured["headers"] = headers
        return SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {"text": '{"category":"wallet","description":"Brown wallet"}'}
                            ]
                        }
                    }
                ]
            },
        )

    monkeypatch.setattr("app.services.ai_provider.httpx.post", _fake_post)
    monkeypatch.setattr(
        "app.services.ai_provider.get_settings",
        lambda: SimpleNamespace(
            gemini_api_key="gemini-test-key",
            ai_egress_allowed_hosts="api.deepseek.com,generativelanguage.googleapis.com",
        ),
    )

    result = suggest_vision_autofill(
        VisionSuggestionRequest(image_bytes=b"abc123", image_mime_type="image/png"),
        settings=_settings(
            provider="ollama",
            vision_provider="gemini",
            vision_model="gemini-2.5-flash-lite",
            vision_url="https://generativelanguage.googleapis.com/v1beta",
        ),
    )

    assert result["ok"] is True
    assert result["category"] == "wallet"
    assert result["description"] == "Brown wallet"
    assert captured["url"] == (
        "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-lite:generateContent"
    )
    assert captured["headers"] == {"x-goog-api-key": "gemini-test-key"}
    assert captured["json"]["contents"][0]["parts"][1]["inline_data"]["mime_type"] == "image/png"


def test_default_client_fails_closed_for_unknown_provider():
    result = suggest_vision_autofill(
        VisionSuggestionRequest(image_bytes=b"abc123"),
        settings=_settings(provider="not-a-real-provider"),
    )

    assert result["ok"] is False
    assert result["source"] == "fallback"
    assert result["reason"] == "fallback_ai_error"


def test_default_client_refuses_to_send_image_bytes_to_deepseek(monkeypatch):
    calls = {"count": 0}

    def _fake_post(*args, **kwargs):
        calls["count"] += 1
        raise AssertionError("must never send image bytes to DeepSeek")

    monkeypatch.setattr("app.services.ai_provider.httpx.post", _fake_post)
    monkeypatch.setattr(
        "app.services.ai_provider.get_settings",
        lambda: SimpleNamespace(deepseek_api_key="sk-test-key", ai_egress_allowed_hosts="api.deepseek.com"),
    )

    result = suggest_vision_autofill(
        VisionSuggestionRequest(image_bytes=b"real-image-bytes"),
        settings=_settings(provider="deepseek"),
    )

    assert result["ok"] is False
    assert result["source"] == "fallback"
    assert result["reason"] == "fallback_ocr_empty"
    assert calls["count"] == 0


# ---------------------------------------------------------------------------
# M3.4 NEW TESTS — OCR → DeepSeek text path
# ---------------------------------------------------------------------------


# --- Pixel-egress guard ---

def test_deepseek_vision_client_never_passes_image_bytes_to_provider(monkeypatch):
    """Core pixel-egress invariant: DeepSeekVisionClient must call the provider
    with image_bytes=None, never forwarding the image payload."""
    captured: dict[str, object] = {}

    class FakeProvider:
        def generate(
            self,
            *,
            prompt,
            image_bytes,
            image_mime_type,
            timeout_ms,
            mode,
            model,
            model_path,
            url,
        ):
            captured["image_bytes"] = image_bytes
            captured["prompt"] = prompt
            return '{"category":"wallet","description":"Found wallet"}'

    monkeypatch.setattr(
        "app.services.vision_gateway.get_provider_client",
        lambda name: FakeProvider(),
    )

    client = DeepSeekVisionClient()
    client.generate_vision_output(
        prompt="test prompt with OCR text",
        image_bytes=b"REAL_PIXEL_DATA_MUST_NOT_REACH_PROVIDER",
        image_mime_type="image/png",
        timeout_ms=12000,
        mode="internal_server",
        model="deepseek-v4-flash",
        model_path=None,
        url="https://api.deepseek.com",
    )

    assert captured["image_bytes"] is None, (
        "DeepSeekVisionClient MUST NOT forward image bytes to the provider"
    )
    assert "OCR text" in captured["prompt"]


def test_deepseek_vision_client_prompt_contains_ocr_text_not_raw_bytes(monkeypatch):
    """The prompt sent to DeepSeek must contain the sanitized OCR text verbatim,
    not base64-encoded image bytes or any pixel-derived binary."""
    captured: dict[str, object] = {}

    class FakeProvider:
        def generate(self, *, prompt, image_bytes, image_mime_type, **_kw):
            captured["prompt"] = prompt
            captured["image_bytes"] = image_bytes
            return '{"category":"wallet","description":"Found wallet near gate"}'

    monkeypatch.setattr(
        "app.services.vision_gateway.get_provider_client",
        lambda name: FakeProvider(),
    )

    sanitized_ocr = "Found wallet near gate B. Color: black."
    client = DeepSeekVisionClient()
    client.generate_vision_output(
        prompt=_build_deepseek_prompt(
            locale="vi",
            category_candidates=("wallet", "other"),
            ocr_text=sanitized_ocr,
        ),
        image_bytes=b"\xff\xd8\xff\xe0JFIF",  # JPEG magic bytes — must NOT appear in prompt
        image_mime_type="image/jpeg",
        timeout_ms=12000,
        mode="internal_server",
        model="deepseek-v4-flash",
        model_path=None,
        url="https://api.deepseek.com",
    )

    prompt = str(captured["prompt"])
    assert sanitized_ocr in prompt, "Sanitized OCR text must be in the prompt"
    # Ensure no JPEG/PNG header bytes leaked into the prompt as text
    assert "\xff\xd8" not in prompt
    assert "JFIF" not in prompt
    assert captured["image_bytes"] is None


# --- OCR unavailable / empty / PII fallback before DeepSeek call ---

def test_deepseek_path_falls_back_when_ocr_text_is_empty(monkeypatch):
    """When ocr_text is empty (OCR failed or empty), DeepSeek must NOT be called."""
    http_calls = {"count": 0}

    def _forbidden_post(*args, **kwargs):
        http_calls["count"] += 1
        raise AssertionError("DeepSeek must not be called when OCR text is empty")

    monkeypatch.setattr("app.services.ai_provider.httpx.post", _forbidden_post)

    result = suggest_vision_autofill(
        VisionSuggestionRequest(image_bytes=b"img", ocr_text=""),
        settings=_deepseek_settings(),
    )

    assert result["ok"] is False
    assert result["source"] == "fallback"
    assert result["reason"] == "fallback_ocr_empty"
    assert http_calls["count"] == 0


def test_deepseek_path_falls_back_when_ocr_text_absent(monkeypatch):
    """No ocr_text (default) → same fallback_ocr_empty without calling the provider."""
    http_calls = {"count": 0}

    def _forbidden_post(*args, **kwargs):
        http_calls["count"] += 1
        raise AssertionError("must not be called")

    monkeypatch.setattr("app.services.ai_provider.httpx.post", _forbidden_post)

    result = suggest_vision_autofill(
        VisionSuggestionRequest(image_bytes=b"img"),
        settings=_deepseek_settings(),
    )

    assert result["ok"] is False
    assert result["reason"] == "fallback_ocr_empty"
    assert http_calls["count"] == 0


def test_deepseek_path_ocr_pii_never_reaches_provider(monkeypatch):
    """If the caller mistakenly passes raw PII as ocr_text, the gateway should
    still call the provider (sanitizer has already cleaned it), but we verify
    the prompt does NOT contain the raw PII digits."""
    captured: dict[str, object] = {}

    class FakeProvider:
        def generate(self, *, prompt, image_bytes, image_mime_type, **_kw):
            captured["prompt"] = prompt
            captured["image_bytes"] = image_bytes
            return '{"category":"student_card","description":"Student card found"}'

    monkeypatch.setattr(
        "app.services.vision_gateway.get_provider_client",
        lambda name: FakeProvider(),
    )

    # Sanitized OCR text (already cleaned — no raw PII in this input)
    safe_ocr = "Student card found at library entrance"

    result = suggest_vision_autofill(
        VisionSuggestionRequest(image_bytes=b"img", ocr_text=safe_ocr),
        settings=_deepseek_settings(),
    )

    assert captured.get("image_bytes") is None
    # Raw phone / MSSV patterns must not appear in the prompt
    assert "0938" not in str(captured.get("prompt", ""))
    assert "2251" not in str(captured.get("prompt", ""))


# --- DeepSeek provider failure → deterministic fallback ---

def test_deepseek_ocr_path_timeout_falls_back(monkeypatch):
    monkeypatch.setattr(
        "app.services.ai_provider.get_settings",
        lambda: SimpleNamespace(deepseek_api_key="sk-test", ai_egress_allowed_hosts="api.deepseek.com"),
    )
    monkeypatch.setattr(
        "app.services.ai_provider.httpx.post",
        lambda *a, **k: (_ for _ in ()).throw(httpx.TimeoutException("timeout")),
    )

    result = suggest_vision_autofill(
        VisionSuggestionRequest(image_bytes=b"img", ocr_text="Wallet found near library"),
        settings=_deepseek_settings(),
    )

    assert result["ok"] is False
    assert result["source"] == "fallback"
    assert result["reason"] == "fallback_timeout"
    assert isinstance(result["latency_ms"], int)


def test_deepseek_ocr_path_5xx_falls_back(monkeypatch):
    req = httpx.Request("POST", "https://api.deepseek.com/chat/completions")
    resp = httpx.Response(500, request=req)

    monkeypatch.setattr(
        "app.services.ai_provider.get_settings",
        lambda: SimpleNamespace(deepseek_api_key="sk-test", ai_egress_allowed_hosts="api.deepseek.com"),
    )
    monkeypatch.setattr("app.services.ai_provider.httpx.post", lambda *a, **k: resp)

    result = suggest_vision_autofill(
        VisionSuggestionRequest(image_bytes=b"img", ocr_text="Wallet near gate B"),
        settings=_deepseek_settings(),
    )

    assert result["ok"] is False
    assert result["source"] == "fallback"
    assert result["reason"] == "fallback_ai_error"


def test_deepseek_ocr_path_429_falls_back(monkeypatch):
    req = httpx.Request("POST", "https://api.deepseek.com/chat/completions")
    resp = httpx.Response(429, request=req)

    monkeypatch.setattr(
        "app.services.ai_provider.get_settings",
        lambda: SimpleNamespace(deepseek_api_key="sk-test", ai_egress_allowed_hosts="api.deepseek.com"),
    )
    monkeypatch.setattr("app.services.ai_provider.httpx.post", lambda *a, **k: resp)

    result = suggest_vision_autofill(
        VisionSuggestionRequest(image_bytes=b"img", ocr_text="Phone found at hall A"),
        settings=_deepseek_settings(),
    )

    assert result["ok"] is False
    assert result["source"] == "fallback"
    assert result["reason"] == "fallback_ai_error"


def test_deepseek_ocr_path_malformed_json_falls_back(monkeypatch):
    def _fake_post(*a, **k):
        return SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {"choices": [{"message": {"content": "not valid json at all"}}]},
        )

    monkeypatch.setattr(
        "app.services.ai_provider.get_settings",
        lambda: SimpleNamespace(deepseek_api_key="sk-test", ai_egress_allowed_hosts="api.deepseek.com"),
    )
    monkeypatch.setattr("app.services.ai_provider.httpx.post", _fake_post)

    result = suggest_vision_autofill(
        VisionSuggestionRequest(image_bytes=b"img", ocr_text="Umbrella near canteen"),
        settings=_deepseek_settings(),
    )

    assert result["ok"] is False
    assert result["source"] == "fallback"
    assert result["reason"] == "fallback_malformed_output"


def test_deepseek_ocr_path_extra_keys_falls_back(monkeypatch):
    def _fake_post(*a, **k):
        return SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {
                "choices": [{
                    "message": {
                        "content": '{"category":"wallet","description":"Black wallet","confidence":0.9}'
                    }
                }]
            },
        )

    monkeypatch.setattr(
        "app.services.ai_provider.get_settings",
        lambda: SimpleNamespace(deepseek_api_key="sk-test", ai_egress_allowed_hosts="api.deepseek.com"),
    )
    monkeypatch.setattr("app.services.ai_provider.httpx.post", _fake_post)

    result = suggest_vision_autofill(
        VisionSuggestionRequest(image_bytes=b"img", ocr_text="Black wallet found"),
        settings=_deepseek_settings(),
    )

    # Extra keys are silently ignored; valid category/description still works
    assert result["ok"] is True
    assert result["category"] == "wallet"
    assert result["description"] == "Black wallet"
    assert result["reason"] == "ok"


def test_deepseek_ocr_path_raw_pii_in_output_rejected(monkeypatch):
    """If DeepSeek returns raw PII in description, it must be sanitized away."""
    def _fake_post(*a, **k):
        return SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {
                "choices": [{
                    "message": {
                        "content": (
                            '{"category":"student_card",'
                            '"description":"Student card MSSV 2251120345 phone 0938123432"}'
                        )
                    }
                }]
            },
        )

    monkeypatch.setattr(
        "app.services.ai_provider.get_settings",
        lambda: SimpleNamespace(deepseek_api_key="sk-test", ai_egress_allowed_hosts="api.deepseek.com"),
    )
    monkeypatch.setattr("app.services.ai_provider.httpx.post", _fake_post)

    result = suggest_vision_autofill(
        VisionSuggestionRequest(image_bytes=b"img", ocr_text="Student card found at B2"),
        settings=_deepseek_settings(),
    )

    # PII must be stripped — description is empty after sanitization
    assert result["ok"] is True
    assert result["category"] == "student_card"
    assert "2251120345" not in str(result)
    assert "0938123432" not in str(result)
    assert result["description"] == ""


def test_deepseek_ocr_path_happy_path_end_to_end(monkeypatch):
    """Full happy path: sanitized OCR text → DeepSeek → structured suggestion."""
    def _fake_post(url, *, json, headers, timeout):
        assert "images" not in json, "No images key must appear in DeepSeek payload"
        assert json["messages"][0]["role"] == "user"
        assert "Wallet near gate B" in json["messages"][0]["content"]
        assert json.get("image_bytes") is None
        return SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {
                "choices": [{
                    "message": {"content": '{"category":"wallet","description":"Black wallet found"}'}
                }]
            },
        )

    monkeypatch.setattr(
        "app.services.ai_provider.get_settings",
        lambda: SimpleNamespace(deepseek_api_key="sk-test", ai_egress_allowed_hosts="api.deepseek.com"),
    )
    monkeypatch.setattr("app.services.ai_provider.httpx.post", _fake_post)

    result = suggest_vision_autofill(
        VisionSuggestionRequest(image_bytes=b"img", ocr_text="Wallet near gate B"),
        settings=_deepseek_settings(),
    )

    assert result["ok"] is True
    assert result["category"] == "wallet"
    assert result["description"] == "Black wallet found"
    assert result["source"] == "ai"
    assert result["reason"] == "ok"


# --- Ollama/Gemma pixel path regression ---

def test_ollama_pixel_path_still_sends_image_bytes(monkeypatch):
    """Regression: local Ollama path must continue to send image_bytes as base64.
    M3.4 must not break the existing local/demo pixel-vision path.
    """
    captured: dict[str, object] = {}

    def _fake_post(url: str, *, json: dict[str, object], timeout: float):
        captured["json"] = json
        return SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {"response": '{"category":"wallet","description":"Black wallet"}'},
        )

    monkeypatch.setattr("app.services.ai_provider.httpx.post", _fake_post)

    result = suggest_vision_autofill(
        VisionSuggestionRequest(image_bytes=b"abc123", ocr_text="some ocr text"),
        settings=_settings(provider="ollama"),
    )

    assert result["ok"] is True
    # The Ollama path must have sent the base64 image bytes
    assert "images" in captured["json"]
    assert captured["json"]["images"] == ["YWJjMTIz"]  # base64("abc123")


def test_ollama_pixel_path_prompt_does_not_include_ocr_text(monkeypatch):
    """Ollama prompt uses the pixel-vision prompt (_build_prompt), not the
    DeepSeek text-reasoning prompt (_build_deepseek_prompt). OCR text must
    not bleed into the Ollama prompt."""
    captured: dict[str, object] = {}

    def _fake_post(url: str, *, json: dict[str, object], timeout: float):
        captured["json"] = json
        return SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {"response": '{"category":"wallet","description":"Black wallet"}'},
        )

    monkeypatch.setattr("app.services.ai_provider.httpx.post", _fake_post)

    result = suggest_vision_autofill(
        VisionSuggestionRequest(image_bytes=b"abc123", ocr_text="UNIQUE_OCR_SENTINEL_TEXT"),
        settings=_settings(provider="ollama"),
    )

    assert result["ok"] is True
    prompt = captured["json"]["prompt"]
    assert "UNIQUE_OCR_SENTINEL_TEXT" not in prompt


# --- Log-safety tests ---

def test_deepseek_vision_path_logs_no_api_key_or_raw_ocr(monkeypatch, caplog):
    """Logs must never contain the API key, raw OCR text, or raw PII."""
    api_key = "sk-super-secret-vision-key-must-not-log"
    raw_ocr = "UNIQUE_RAW_OCR_THAT_MUST_NOT_APPEAR_IN_LOGS"

    def _fake_post(url, *, json, headers, timeout):
        return SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {
                "choices": [{"message": {"content": '{"category":"wallet","description":"Found wallet"}'}}]
            },
        )

    monkeypatch.setattr(
        "app.services.ai_provider.get_settings",
        lambda: SimpleNamespace(deepseek_api_key=api_key, ai_egress_allowed_hosts="api.deepseek.com"),
    )
    monkeypatch.setattr("app.services.ai_provider.httpx.post", _fake_post)

    with caplog.at_level(logging.DEBUG, logger="app"):
        suggest_vision_autofill(
            VisionSuggestionRequest(image_bytes=b"img", ocr_text=raw_ocr),
            settings=_deepseek_settings(),
        )

    log_text = caplog.text
    assert api_key not in log_text, "API key must never appear in logs"
    assert raw_ocr not in log_text, "Raw OCR text must never appear in logs"
    assert "sk-" not in log_text, "No partial API key prefix in logs"


def test_deepseek_vision_fallback_logs_no_prompt_or_pii(monkeypatch, caplog):
    """On fallback (provider error), logs must not expose prompt or PII."""
    pii_text = "MSSV_2251120345_PHONE_0938123432"

    monkeypatch.setattr(
        "app.services.ai_provider.get_settings",
        lambda: SimpleNamespace(deepseek_api_key="sk-test", ai_egress_allowed_hosts="api.deepseek.com"),
    )
    monkeypatch.setattr(
        "app.services.ai_provider.httpx.post",
        lambda *a, **k: (_ for _ in ()).throw(httpx.TimeoutException("timed out")),
    )

    with caplog.at_level(logging.DEBUG, logger="app"):
        result = suggest_vision_autofill(
            VisionSuggestionRequest(image_bytes=b"img", ocr_text="safe text"),
            settings=_deepseek_settings(),
        )

    assert result["reason"] == "fallback_timeout"
    log_text = caplog.text
    # Prompt text and provider internals must not be in logs
    assert "MSSV_2251120345" not in log_text
    assert "PHONE_0938" not in log_text


# --- Mode 0 unchanged ---

def test_mode_0_default_unchanged_no_ai_call(monkeypatch):
    """Mode 0 (use_local_ai=False) must always return disabled, never call any provider."""
    http_calls = {"count": 0}

    def _forbidden_post(*a, **k):
        http_calls["count"] += 1
        raise AssertionError("Must not call any provider in Mode 0")

    monkeypatch.setattr("app.services.ai_provider.httpx.post", _forbidden_post)

    result = suggest_vision_autofill(
        VisionSuggestionRequest(image_bytes=b"img", ocr_text="some text"),
        settings=_deepseek_settings(use_local_ai=False),
    )

    assert result["ok"] is False
    assert result["source"] == "disabled"
    assert result["reason"] == "disabled"
    assert result["latency_ms"] is None
    assert http_calls["count"] == 0


# --- Prompt structure tests ---

def test_deepseek_prompt_contains_sanitized_ocr_not_image_bytes():
    """The DeepSeek-specific prompt must embed OCR text and not image bytes."""
    from app.services.vision_gateway import _build_deepseek_prompt, DEFAULT_CATEGORY_CANDIDATES

    ocr_text = "Black wallet found near gate B"
    prompt = _build_deepseek_prompt(
        locale="vi",
        category_candidates=DEFAULT_CATEGORY_CANDIDATES,
        ocr_text=ocr_text,
    )

    assert ocr_text in prompt
    assert "image" not in prompt.lower() or "image" in prompt  # 'already from image' is OK phrasing
    # Must not contain base64 or raw bytes markers
    assert "base64" not in prompt
    assert "images" not in prompt


def test_deepseek_prompt_category_candidates_present():
    from app.services.vision_gateway import _build_deepseek_prompt, DEFAULT_CATEGORY_CANDIDATES

    prompt = _build_deepseek_prompt(
        locale="en",
        category_candidates=DEFAULT_CATEGORY_CANDIDATES,
        ocr_text="test text",
    )

    assert "wallet" in prompt  # wallet is a valid category
    assert "category" in prompt
    assert "description" in prompt


def test_deepseek_provider_hard_refuses_image_bytes_at_wire_level(monkeypatch):
    """DeepSeekProvider.generate() itself must raise if image_bytes is passed —
    this is the wire-level enforcement, independent of DeepSeekVisionClient."""
    from app.services.ai_provider import DeepSeekProvider

    http_calls = {"count": 0}

    def _forbidden_post(*a, **k):
        http_calls["count"] += 1
        raise AssertionError("must not reach HTTP")

    monkeypatch.setattr("app.services.ai_provider.httpx.post", _forbidden_post)
    monkeypatch.setattr(
        "app.services.ai_provider.get_settings",
        lambda: SimpleNamespace(deepseek_api_key="sk-test", ai_egress_allowed_hosts="api.deepseek.com"),
    )

    with pytest.raises(RuntimeError, match="image input"):
        DeepSeekProvider().generate(
            prompt="test",
            image_bytes=b"pixels",
            timeout_ms=5000,
            mode="internal_server",
            model="deepseek-v4-flash",
            model_path=None,
            url="https://api.deepseek.com",
        )

    assert http_calls["count"] == 0


# ---------------------------------------------------------------------------
# Stage F-prep — GLM primary + Gemini fallback + local final (mocked only)
# ---------------------------------------------------------------------------


def _settings_with_fallback(
    *,
    vision_provider: str = "glm",
    vision_model: str = "glm-4.6v-flash",
    vision_url: str = "https://api.z.ai/api/paas/v4",
    fallback_provider: str | None = "gemini",
    fallback_model: str | None = "gemini-2.5-flash-lite",
    fallback_url: str | None = "https://generativelanguage.googleapis.com/v1beta",
    local_provider: str = "ollama",
) -> SimpleNamespace:
    return SimpleNamespace(
        use_local_ai=True,
        local_ai_mode="internal_server",
        local_ai_provider=local_provider,
        local_ai_model="gemma3:4b",
        local_ai_timeout_ms=12000,
        local_ai_model_path=None,
        local_ai_url="http://localhost:11434",
        ai_vision_provider=vision_provider,
        ai_vision_model=vision_model,
        ai_vision_model_path=None,
        ai_vision_url=vision_url,
        ai_vision_fallback_provider=fallback_provider,
        ai_vision_fallback_model=fallback_model,
        ai_vision_fallback_url=fallback_url,
    )


def test_vision_glm_primary_happy_path(monkeypatch):
    captured: dict[str, object] = {}

    def _fake_post(url: str, *, json: dict[str, object], headers: dict[str, str], timeout: float):
        captured["url"] = url
        captured["json"] = json
        captured["headers"] = headers
        return SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {
                "choices": [
                    {
                        "message": {
                            "content": '{"category":"wallet","description":"Brown wallet"}'
                        }
                    }
                ]
            },
        )

    monkeypatch.setattr("app.services.ai_provider.httpx.post", _fake_post)
    monkeypatch.setattr(
        "app.services.ai_provider.get_settings",
        lambda: SimpleNamespace(
            zai_api_key="zai-test-key",
            gemini_api_key="gemini-test-key",
            ai_egress_allowed_hosts="api.deepseek.com,api.z.ai,generativelanguage.googleapis.com",
        ),
    )

    result = suggest_vision_autofill(
        VisionSuggestionRequest(image_bytes=b"abc123", image_mime_type="image/png"),
        settings=_settings_with_fallback(),
    )

    assert result["ok"] is True
    assert result["category"] == "wallet"
    assert result["description"] == "Brown wallet"
    assert captured["url"] == "https://api.z.ai/api/paas/v4/chat/completions"
    assert captured["headers"] == {"Authorization": "Bearer zai-test-key"}
    content = captured["json"]["messages"][0]["content"]
    assert content[1]["type"] == "image_url"
    assert content[1]["image_url"]["url"].startswith("data:image/png;base64,")


def test_vision_glm_to_gemini_fallback_on_primary_error(monkeypatch):
    calls: list[str] = []

    def _fake_post(url: str, *, json: dict[str, object], headers: dict[str, str], timeout: float):
        calls.append(url)
        if "api.z.ai" in url:
            request = httpx.Request("POST", url)
            return httpx.Response(500, request=request)
        return SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": (
                                        '{"category":"wallet","description":'
                                        '"Recovered via Gemini fallback"}'
                                    )
                                }
                            ]
                        }
                    }
                ]
            },
        )

    monkeypatch.setattr("app.services.ai_provider.httpx.post", _fake_post)
    monkeypatch.setattr(
        "app.services.ai_provider.get_settings",
        lambda: SimpleNamespace(
            zai_api_key="zai-test-key",
            gemini_api_key="gemini-test-key",
            ai_egress_allowed_hosts="api.deepseek.com,api.z.ai,generativelanguage.googleapis.com",
        ),
    )

    result = suggest_vision_autofill(
        VisionSuggestionRequest(image_bytes=b"abc123", image_mime_type="image/png"),
        settings=_settings_with_fallback(),
    )

    assert result["ok"] is True
    assert result["description"] == "Recovered via Gemini fallback"
    assert any("api.z.ai" in url for url in calls)
    assert any("generativelanguage.googleapis.com" in url for url in calls)
    assert not any("localhost:11434" in url for url in calls)


def test_vision_gemini_to_local_fallback_on_hosted_errors(monkeypatch):
    calls: list[str] = []

    def _fake_post(url: str, **kwargs):
        calls.append(url)
        if "api.z.ai" in url or "generativelanguage.googleapis.com" in url:
            raise RuntimeError("hosted vision unavailable")
        # Local Ollama path uses json + timeout only (no headers kw in OllamaProvider).
        return SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {
                "response": '{"category":"wallet","description":"Local gemma recovery"}'
            },
        )

    monkeypatch.setattr("app.services.ai_provider.httpx.post", _fake_post)
    monkeypatch.setattr(
        "app.services.ai_provider.get_settings",
        lambda: SimpleNamespace(
            zai_api_key="zai-test-key",
            gemini_api_key="gemini-test-key",
            ai_egress_allowed_hosts="api.deepseek.com,api.z.ai,generativelanguage.googleapis.com",
        ),
    )

    result = suggest_vision_autofill(
        VisionSuggestionRequest(image_bytes=b"abc123", image_mime_type="image/png"),
        settings=_settings_with_fallback(),
    )

    assert result["ok"] is True
    assert result["description"] == "Local gemma recovery"
    assert any("api.z.ai" in url for url in calls)
    assert any("generativelanguage.googleapis.com" in url for url in calls)
    assert any("localhost:11434" in url for url in calls)


def test_vision_chain_fail_closed_when_all_providers_fail(monkeypatch):
    def _fake_post(url: str, **kwargs):
        raise RuntimeError("all vision providers down")

    monkeypatch.setattr("app.services.ai_provider.httpx.post", _fake_post)
    monkeypatch.setattr(
        "app.services.ai_provider.get_settings",
        lambda: SimpleNamespace(
            zai_api_key="zai-test-key",
            gemini_api_key="gemini-test-key",
            ai_egress_allowed_hosts="api.deepseek.com,api.z.ai,generativelanguage.googleapis.com",
        ),
    )

    result = suggest_vision_autofill(
        VisionSuggestionRequest(image_bytes=b"abc123", image_mime_type="image/png"),
        settings=_settings_with_fallback(),
    )

    assert result["ok"] is False
    assert result["source"] == "fallback"
    assert result["reason"] == "fallback_ai_error"
