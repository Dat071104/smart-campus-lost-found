from __future__ import annotations

import io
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


def _settings(*, use_local_ai: bool = True, mode: str = "local_demo") -> SimpleNamespace:
    return SimpleNamespace(
        use_local_ai=use_local_ai,
        local_ai_mode=mode,
        local_ai_model="gemma3:4b",
        local_ai_timeout_ms=12000,
        local_ai_model_path=None,
        local_ai_url="http://localhost:11434",
    )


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
    assert response.json() == {
        "ok": False,
        "category": "",
        "description": "",
        "source": "disabled",
        "reason": "disabled",
        "latency_ms": None,
    }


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
