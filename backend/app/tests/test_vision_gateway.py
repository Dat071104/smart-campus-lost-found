from types import SimpleNamespace

import httpx

from app.services.vision_gateway import (
    HttpVisionClient,
    VisionSuggestionRequest,
    suggest_vision_autofill,
)
from app.services.vision_merge import merge_ocr_and_vision_suggestions


class FakeVisionClient:
    def __init__(self, response: str | None = None, error: Exception | None = None) -> None:
        self.response = response
        self.error = error
        self.calls = 0

    def generate_vision_output(self, **_kwargs) -> str:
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
    )


def _ocr_result(*, ok: bool, text: str, source: str = "ocr", reason: str = "ok") -> dict[str, object]:
    return {
        "ok": ok,
        "text": text,
        "source": source,
        "reason": reason,
        "latency_ms": 4,
    }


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

    assert result == {
        "ok": False,
        "category": "",
        "description": "",
        "source": "disabled",
        "reason": "disabled",
        "latency_ms": None,
    }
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


def test_extra_keys_fail_closed():
    result = suggest_vision_autofill(
        VisionSuggestionRequest(image_bytes=b"image-bytes"),
        client=FakeVisionClient(
            response='{"category":"wallet","description":"Black wallet","confidence":0.9}'
        ),
        settings=_settings(),
    )

    assert result["ok"] is False
    assert result["category"] == ""
    assert result["description"] == ""
    assert result["reason"] == "fallback_malformed_output"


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


def test_merge_prefers_vision_when_available():
    draft = merge_ocr_and_vision_suggestions(
        _ocr_result(ok=True, text="OCR fallback text"),
        {
            "ok": True,
            "category": "wallet",
            "description": "Black wallet with zipper",
            "source": "ai",
            "reason": "ok",
            "latency_ms": 9,
        },
    )

    assert draft == {
        "category": "wallet",
        "description": "Black wallet with zipper",
    }


def test_merge_falls_back_to_ocr_when_vision_fails():
    draft = merge_ocr_and_vision_suggestions(
        _ocr_result(ok=True, text="Found item near library"),
        {
            "ok": False,
            "category": "",
            "description": "",
            "source": "fallback",
            "reason": "fallback_timeout",
            "latency_ms": 12,
        },
    )

    assert draft == {
        "category": "",
        "description": "Found item near library",
    }


def test_merge_returns_empty_when_both_sources_fail():
    draft = merge_ocr_and_vision_suggestions(
        _ocr_result(ok=False, text="", source="fallback", reason="ocr_error"),
        {
            "ok": False,
            "category": "",
            "description": "",
            "source": "fallback",
            "reason": "fallback_ai_error",
            "latency_ms": 7,
        },
    )

    assert draft == {
        "category": "",
        "description": "",
    }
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
    assert result["reason"] == "fallback_ai_error"
    assert calls["count"] == 0
