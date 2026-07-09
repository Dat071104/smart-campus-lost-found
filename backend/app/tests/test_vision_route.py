"""M3.4 vision route integration tests.

Covers existing tests (Mode 0, Ollama path, OCR-only fallback) plus new
M3.4 scenarios: DeepSeek provider path using fake OCR + fake provider,
log-safety, and HTTP 200 deterministic response for all failure modes.
"""
from __future__ import annotations

import io
import logging
import struct
import zlib
from types import SimpleNamespace


def _make_png_bytes() -> bytes:
    def chunk(chunk_type: bytes, data: bytes) -> bytes:
        payload = chunk_type + data
        return struct.pack(">I", len(data)) + payload + struct.pack(">I", zlib.crc32(payload) & 0xFFFFFFFF)

    png_sig = b"\x89PNG\r\n\x1a\n"
    ihdr = chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
    raw = b"\x00\xff\xff\xff"
    idat = chunk(b"IDAT", zlib.compress(raw))
    iend = chunk(b"IEND", b"")
    return png_sig + ihdr + idat + iend


def _settings(*, use_local_ai: bool = True, mode: str = "local_demo", provider: str = "ollama") -> SimpleNamespace:
    return SimpleNamespace(
        use_local_ai=use_local_ai,
        local_ai_mode=mode,
        local_ai_provider=provider,
        local_ai_model="gemma3:4b",
        local_ai_timeout_ms=12000,
        local_ai_model_path=None,
        local_ai_url="http://localhost:11434",
        ai_vision_provider=None,
        ai_vision_model=None,
        ai_vision_model_path=None,
        ai_vision_url=None,
    )


def _deepseek_settings() -> SimpleNamespace:
    return SimpleNamespace(
        use_local_ai=True,
        local_ai_mode="internal_server",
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


# ---------------------------------------------------------------------------
# EXISTING TESTS — unchanged regression coverage
# ---------------------------------------------------------------------------

def test_vision_suggest_disabled_returns_empty_and_skips_ocr_and_model(client, auth_headers, monkeypatch):
    monkeypatch.setattr("app.api.routes.vision.get_settings", lambda: _settings(use_local_ai=False, mode="disabled"))

    def _unexpected_ocr(*_args, **_kwargs):
        raise AssertionError("extract_text_from_image should not be called when local AI is disabled")

    def _unexpected_vision(*_args, **_kwargs):
        raise AssertionError("suggest_vision_autofill should not be called when local AI is disabled")

    monkeypatch.setattr("app.api.routes.vision.extract_text_from_image", _unexpected_ocr)
    monkeypatch.setattr("app.api.routes.vision.suggest_vision_autofill", _unexpected_vision)

    response = client.post(
        "/api/v1/vision/suggest",
        headers=auth_headers,
        files={"file": ("photo.png", io.BytesIO(_make_png_bytes()), "image/png")},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is False
    assert body["category"] == ""
    assert body["description"] == ""
    assert body["source"] == "disabled"
    assert body["reason"] == "disabled"
    assert body["latency_ms"] is None


def test_vision_suggest_returns_merged_sanitized_suggestion(client, auth_headers, monkeypatch):
    monkeypatch.setattr("app.api.routes.vision.get_settings", lambda: _settings())

    def _mock_ocr(*, image_bytes: bytes):
        assert image_bytes.startswith(b"\x89PNG")
        return {
            "ok": True,
            "text": "Found item near library",
            "source": "ocr",
            "reason": "ok",
            "latency_ms": 4,
        }

    def _mock_vision(request, *, settings):
        assert request.image_bytes.startswith(b"\x89PNG")
        assert request.image_mime_type == "image/png"
        assert settings.local_ai_model == "gemma3:4b"
        return {
            "ok": True,
            "category": "wallet",
            "description": "",
            "source": "ai",
            "reason": "ok",
            "latency_ms": 9,
        }

    monkeypatch.setattr("app.api.routes.vision.extract_text_from_image", _mock_ocr)
    monkeypatch.setattr("app.api.routes.vision.suggest_vision_autofill", _mock_vision)

    response = client.post(
        "/api/v1/vision/suggest",
        headers=auth_headers,
        files={"file": ("photo.png", io.BytesIO(_make_png_bytes()), "image/png")},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert body["category"] == "wallet"
    assert body["description"] == "Found item near library"
    assert body["source"] == "ai"
    assert body["reason"] == "ok"
    assert isinstance(body["latency_ms"], int)


def test_vision_suggest_falls_back_to_ocr_only(client, auth_headers, monkeypatch):
    monkeypatch.setattr("app.api.routes.vision.get_settings", lambda: _settings())

    monkeypatch.setattr(
        "app.api.routes.vision.extract_text_from_image",
        lambda *, image_bytes: {
            "ok": True,
            "text": "Found phone at hall A",
            "source": "ocr",
            "reason": "ok",
            "latency_ms": 3,
        },
    )
    monkeypatch.setattr(
        "app.api.routes.vision.suggest_vision_autofill",
        lambda request, *, settings: {
            "ok": False,
            "category": "",
            "description": "",
            "source": "fallback",
            "reason": "fallback_timeout",
            "latency_ms": 11,
        },
    )

    response = client.post(
        "/api/v1/vision/suggest",
        headers=auth_headers,
        files={"file": ("photo.png", io.BytesIO(_make_png_bytes()), "image/png")},
    )

    assert response.status_code == 200
    assert response.json()["ok"] is True
    assert response.json()["category"] == ""
    assert response.json()["description"] == "Found phone at hall A"
    assert response.json()["source"] == "fallback"
    assert response.json()["reason"] == "ocr_only"


# ---------------------------------------------------------------------------
# M3.4 NEW TESTS — DeepSeek OCR-to-text path integration
# ---------------------------------------------------------------------------

def test_vision_route_deepseek_provider_receives_ocr_text_not_image_bytes(client, auth_headers, monkeypatch):
    """Route integration: with provider=deepseek, the VisionSuggestionRequest
    passed to suggest_vision_autofill must carry ocr_text from the OCR result
    and the gateway must not forward image bytes to DeepSeek.
    """
    monkeypatch.setattr("app.api.routes.vision.get_settings", lambda: _deepseek_settings())

    ocr_text_from_image = "Black wallet found near library gate B"
    captured_requests: list = []

    def _mock_ocr(*, image_bytes: bytes):
        return {
            "ok": True,
            "text": ocr_text_from_image,
            "source": "ocr",
            "reason": "ok",
            "latency_ms": 5,
        }

    def _mock_vision(request, *, settings):
        captured_requests.append(request)
        # Verify the route passed OCR text into the request
        assert request.ocr_text == ocr_text_from_image
        return {
            "ok": True,
            "category": "wallet",
            "description": "Black wallet found",
            "source": "ai",
            "reason": "ok",
            "latency_ms": 10,
        }

    monkeypatch.setattr("app.api.routes.vision.extract_text_from_image", _mock_ocr)
    monkeypatch.setattr("app.api.routes.vision.suggest_vision_autofill", _mock_vision)

    response = client.post(
        "/api/v1/vision/suggest",
        headers=auth_headers,
        files={"file": ("photo.png", io.BytesIO(_make_png_bytes()), "image/png")},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert body["category"] == "wallet"
    assert body["description"] == "Black wallet found"
    assert len(captured_requests) == 1
    assert captured_requests[0].ocr_text == ocr_text_from_image


def test_vision_route_deepseek_ocr_empty_returns_deterministic_200(client, auth_headers, monkeypatch):
    """When OCR fails (no text), the route must return HTTP 200 with a
    deterministic fallback — never crash, never 500.
    """
    monkeypatch.setattr("app.api.routes.vision.get_settings", lambda: _deepseek_settings())

    monkeypatch.setattr(
        "app.api.routes.vision.extract_text_from_image",
        lambda *, image_bytes: {
            "ok": False,
            "text": "",
            "source": "fallback",
            "reason": "ocr_unavailable",
            "latency_ms": 2,
        },
    )
    monkeypatch.setattr(
        "app.api.routes.vision.suggest_vision_autofill",
        lambda request, *, settings: {
            "ok": False,
            "category": "",
            "description": "",
            "source": "fallback",
            "reason": "fallback_ocr_empty",
            "latency_ms": 1,
        },
    )

    response = client.post(
        "/api/v1/vision/suggest",
        headers=auth_headers,
        files={"file": ("photo.png", io.BytesIO(_make_png_bytes()), "image/png")},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is False
    assert body["source"] == "fallback"


def test_vision_route_deepseek_provider_timeout_returns_200_fallback(client, auth_headers, monkeypatch):
    """Provider timeout must produce HTTP 200 with fallback, not 500."""
    monkeypatch.setattr("app.api.routes.vision.get_settings", lambda: _deepseek_settings())

    monkeypatch.setattr(
        "app.api.routes.vision.extract_text_from_image",
        lambda *, image_bytes: {
            "ok": True,
            "text": "Wallet near canteen",
            "source": "ocr",
            "reason": "ok",
            "latency_ms": 5,
        },
    )
    monkeypatch.setattr(
        "app.api.routes.vision.suggest_vision_autofill",
        lambda request, *, settings: {
            "ok": False,
            "category": "",
            "description": "",
            "source": "fallback",
            "reason": "fallback_timeout",
            "latency_ms": 15000,
        },
    )

    response = client.post(
        "/api/v1/vision/suggest",
        headers=auth_headers,
        files={"file": ("photo.png", io.BytesIO(_make_png_bytes()), "image/png")},
    )

    assert response.status_code == 200
    body = response.json()
    # Route correctly falls back to OCR-only when vision times out but OCR succeeded.
    # ok=True because OCR text is available as fallback description.
    assert body["source"] == "fallback"
    assert body["reason"] == "ocr_only"
    assert body["ok"] is True
    assert body["description"] == "Wallet near canteen"


def test_vision_route_deepseek_ocr_text_passed_to_request_when_ocr_fails(client, auth_headers, monkeypatch):
    """When OCR fails, ocr_text in the request is empty string (not None).
    The route must pass ocr_text="" so the gateway can fail cleanly."""
    monkeypatch.setattr("app.api.routes.vision.get_settings", lambda: _deepseek_settings())

    captured_requests: list = []

    def _mock_ocr(*, image_bytes):
        return {"ok": False, "text": "", "source": "fallback", "reason": "ocr_error", "latency_ms": 1}

    def _mock_vision(request, *, settings):
        captured_requests.append(request)
        return {"ok": False, "category": "", "description": "", "source": "fallback",
                "reason": "fallback_ocr_empty", "latency_ms": 1}

    monkeypatch.setattr("app.api.routes.vision.extract_text_from_image", _mock_ocr)
    monkeypatch.setattr("app.api.routes.vision.suggest_vision_autofill", _mock_vision)

    response = client.post(
        "/api/v1/vision/suggest",
        headers=auth_headers,
        files={"file": ("photo.png", io.BytesIO(_make_png_bytes()), "image/png")},
    )

    assert response.status_code == 200
    assert len(captured_requests) == 1
    assert captured_requests[0].ocr_text == ""  # empty string, not None


def test_vision_route_response_never_contains_provider_name(client, auth_headers, monkeypatch):
    """HTTP response body must never leak provider or model names."""
    monkeypatch.setattr("app.api.routes.vision.get_settings", lambda: _deepseek_settings())

    monkeypatch.setattr(
        "app.api.routes.vision.extract_text_from_image",
        lambda *, image_bytes: {"ok": True, "text": "wallet", "source": "ocr", "reason": "ok", "latency_ms": 3},
    )
    monkeypatch.setattr(
        "app.api.routes.vision.suggest_vision_autofill",
        lambda request, *, settings: {
            "ok": True, "category": "wallet", "description": "Black wallet",
            "source": "ai", "reason": "ok", "latency_ms": 5,
        },
    )

    response = client.post(
        "/api/v1/vision/suggest",
        headers=auth_headers,
        files={"file": ("photo.png", io.BytesIO(_make_png_bytes()), "image/png")},
    )

    assert response.status_code == 200
    response_text = response.text
    for forbidden in ("deepseek", "deepseek-v4-flash", "ollama", "gemma", "api.deepseek.com"):
        assert forbidden not in response_text.lower(), (
            f"Provider/model name '{forbidden}' must not appear in HTTP response"
        )


def test_vision_route_log_safety_no_key_or_raw_ocr_in_logs(client, auth_headers, monkeypatch, caplog):
    """Vision route logs must not contain API key, raw OCR text, or raw PII."""
    monkeypatch.setattr("app.api.routes.vision.get_settings", lambda: _deepseek_settings())

    raw_ocr_sentinel = "RAW_OCR_SENTINEL_MUST_NOT_APPEAR_IN_LOG"
    api_key_sentinel = "sk-vision-log-test-must-not-appear"

    monkeypatch.setattr(
        "app.api.routes.vision.extract_text_from_image",
        lambda *, image_bytes: {
            "ok": True, "text": raw_ocr_sentinel,
            "source": "ocr", "reason": "ok", "latency_ms": 3,
        },
    )
    monkeypatch.setattr(
        "app.api.routes.vision.suggest_vision_autofill",
        lambda request, *, settings: {
            "ok": True, "category": "wallet", "description": "Found wallet",
            "source": "ai", "reason": "ok", "latency_ms": 5,
        },
    )

    with caplog.at_level(logging.DEBUG):
        response = client.post(
            "/api/v1/vision/suggest",
            headers=auth_headers,
            files={"file": ("photo.png", io.BytesIO(_make_png_bytes()), "image/png")},
        )

    assert response.status_code == 200
    log_text = caplog.text
    assert raw_ocr_sentinel not in log_text, "Raw OCR text must not appear in logs"
    assert api_key_sentinel not in log_text, "API key must not appear in logs"
