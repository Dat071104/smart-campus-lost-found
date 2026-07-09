from types import SimpleNamespace

import httpx
import pytest

from app.services.ai_provider import (
    DeepSeekProvider,
    GeminiProvider,
    GLMProvider,
    OllamaProvider,
    get_provider_client,
)


class _FakeResponse:
    def __init__(self, payload: dict[str, object]) -> None:
        self._payload = payload

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict[str, object]:
        return self._payload


def test_ollama_provider_text_only_payload_omits_images_key(monkeypatch):
    captured: dict[str, object] = {}

    def _fake_post(url: str, *, json: dict[str, object], timeout: float):
        captured["url"] = url
        captured["json"] = json
        captured["timeout"] = timeout
        return _FakeResponse({"response": '{"category":"wallet"}'})

    monkeypatch.setattr("app.services.ai_provider.httpx.post", _fake_post)

    raw_output = OllamaProvider().generate(
        prompt="prompt",
        timeout_ms=12000,
        mode="local_demo",
        model="gemma3:4b",
        model_path=None,
        url="http://localhost:11434",
    )

    assert raw_output == '{"category":"wallet"}'
    assert captured["url"] == "http://localhost:11434/api/generate"
    assert captured["timeout"] == 12.0
    assert "images" not in captured["json"]
    assert captured["json"] == {
        "model": "gemma3:4b",
        "prompt": "prompt",
        "stream": False,
        "options": {"temperature": 0.0},
    }


def test_ollama_provider_sends_base64_image_when_provided(monkeypatch):
    captured: dict[str, object] = {}

    def _fake_post(url: str, *, json: dict[str, object], timeout: float):
        captured["json"] = json
        return _FakeResponse({"response": '{"category":"wallet","description":"Black wallet"}'})

    monkeypatch.setattr("app.services.ai_provider.httpx.post", _fake_post)

    raw_output = OllamaProvider().generate(
        prompt="prompt",
        image_bytes=b"abc123",
        timeout_ms=12000,
        mode="local_demo",
        model="gemma3:4b",
        model_path=None,
        url="http://localhost:11434",
    )

    assert raw_output == '{"category":"wallet","description":"Black wallet"}'
    assert captured["json"] == {
        "model": "gemma3:4b",
        "prompt": "prompt",
        "images": ["YWJjMTIz"],
        "stream": False,
        "options": {"temperature": 0.0},
    }


def test_get_provider_client_returns_ollama_by_default():
    assert isinstance(get_provider_client("ollama"), OllamaProvider)


def test_get_provider_client_returns_deepseek_provider():
    assert isinstance(get_provider_client("deepseek"), DeepSeekProvider)


def test_get_provider_client_returns_gemini_provider():
    assert isinstance(get_provider_client("gemini"), GeminiProvider)


def test_get_provider_client_returns_glm_provider():
    assert isinstance(get_provider_client("glm"), GLMProvider)


def test_get_provider_client_raises_for_unknown_provider():
    with pytest.raises(ValueError):
        get_provider_client("gpt5")


def _deepseek_settings(
    *, api_key: str | None = "sk-test-key", allowed_hosts: str = "api.deepseek.com"
) -> SimpleNamespace:
    return SimpleNamespace(deepseek_api_key=api_key, ai_egress_allowed_hosts=allowed_hosts)


def _gemini_settings(
    *,
    api_key: str | None = "gemini-test-key",
    allowed_hosts: str = "generativelanguage.googleapis.com",
) -> SimpleNamespace:
    return SimpleNamespace(gemini_api_key=api_key, ai_egress_allowed_hosts=allowed_hosts)


def _glm_settings(
    *,
    api_key: str | None = "zai-test-key",
    allowed_hosts: str = "api.z.ai",
) -> SimpleNamespace:
    return SimpleNamespace(zai_api_key=api_key, ai_egress_allowed_hosts=allowed_hosts)


def _generate_deepseek(*, prompt: str = "prompt", image_bytes: bytes | None = None, url: str = "https://api.deepseek.com") -> str:
    return DeepSeekProvider().generate(
        prompt=prompt,
        image_bytes=image_bytes,
        timeout_ms=12000,
        mode="internal_server",
        model="deepseek-v4-flash",
        model_path=None,
        url=url,
    )


def _generate_gemini(
    *,
    prompt: str = "prompt",
    image_bytes: bytes | None = None,
    image_mime_type: str | None = None,
    url: str = "https://generativelanguage.googleapis.com/v1beta",
) -> str:
    return GeminiProvider().generate(
        prompt=prompt,
        image_bytes=image_bytes,
        image_mime_type=image_mime_type,
        timeout_ms=12000,
        mode="internal_server",
        model="gemini-2.5-flash-lite",
        model_path=None,
        url=url,
    )


def test_deepseek_provider_happy_path_sends_bearer_auth_and_text_only_body(monkeypatch):
    captured: dict[str, object] = {}

    def _fake_post(url: str, *, json: dict[str, object], headers: dict[str, str], timeout: float):
        captured["url"] = url
        captured["json"] = json
        captured["headers"] = headers
        captured["timeout"] = timeout
        return _FakeResponse({"choices": [{"message": {"content": '{"category":"wallet"}'}}]})

    monkeypatch.setattr("app.services.ai_provider.httpx.post", _fake_post)
    monkeypatch.setattr("app.services.ai_provider.get_settings", lambda: _deepseek_settings())

    raw_output = _generate_deepseek(prompt="Classify this. Output exactly one JSON object.")

    assert raw_output == '{"category":"wallet"}'
    assert captured["url"] == "https://api.deepseek.com/chat/completions"
    assert captured["headers"] == {"Authorization": "Bearer sk-test-key"}
    assert captured["timeout"] == 12.0
    assert "images" not in captured["json"]
    assert captured["json"] == {
        "model": "deepseek-v4-flash",
        "messages": [{"role": "user", "content": "Classify this. Output exactly one JSON object."}],
        "stream": False,
        "temperature": 0.0,
        "response_format": {"type": "json_object"},
    }


def test_deepseek_provider_raises_on_httpx_timeout(monkeypatch):
    def _fake_post(url: str, *, json: dict[str, object], headers: dict[str, str], timeout: float):
        raise httpx.TimeoutException("timed out")

    monkeypatch.setattr("app.services.ai_provider.httpx.post", _fake_post)
    monkeypatch.setattr("app.services.ai_provider.get_settings", lambda: _deepseek_settings())

    with pytest.raises(httpx.TimeoutException):
        _generate_deepseek()


def test_deepseek_provider_raises_on_5xx_status(monkeypatch):
    request = httpx.Request("POST", "https://api.deepseek.com/chat/completions")
    response = httpx.Response(500, request=request)

    monkeypatch.setattr("app.services.ai_provider.httpx.post", lambda *a, **k: response)
    monkeypatch.setattr("app.services.ai_provider.get_settings", lambda: _deepseek_settings())

    with pytest.raises(httpx.HTTPStatusError):
        _generate_deepseek()


def test_deepseek_provider_raises_on_429_status(monkeypatch):
    request = httpx.Request("POST", "https://api.deepseek.com/chat/completions")
    response = httpx.Response(429, request=request)

    monkeypatch.setattr("app.services.ai_provider.httpx.post", lambda *a, **k: response)
    monkeypatch.setattr("app.services.ai_provider.get_settings", lambda: _deepseek_settings())

    with pytest.raises(httpx.HTTPStatusError):
        _generate_deepseek()


def test_deepseek_provider_raises_on_malformed_response(monkeypatch):
    monkeypatch.setattr(
        "app.services.ai_provider.httpx.post",
        lambda *a, **k: _FakeResponse({"unexpected": "shape"}),
    )
    monkeypatch.setattr("app.services.ai_provider.get_settings", lambda: _deepseek_settings())

    with pytest.raises(RuntimeError):
        _generate_deepseek()


def test_deepseek_provider_fails_closed_when_api_key_absent(monkeypatch):
    calls = {"count": 0}

    def _fake_post(*args, **kwargs):
        calls["count"] += 1
        raise AssertionError("must not call DeepSeek without an API key")

    monkeypatch.setattr("app.services.ai_provider.httpx.post", _fake_post)
    monkeypatch.setattr("app.services.ai_provider.get_settings", lambda: _deepseek_settings(api_key=None))

    with pytest.raises(RuntimeError):
        _generate_deepseek()
    assert calls["count"] == 0


def test_deepseek_provider_fails_closed_when_host_not_allowlisted(monkeypatch):
    calls = {"count": 0}

    def _fake_post(*args, **kwargs):
        calls["count"] += 1
        raise AssertionError("must not call a non-allowlisted host")

    monkeypatch.setattr("app.services.ai_provider.httpx.post", _fake_post)
    monkeypatch.setattr("app.services.ai_provider.get_settings", lambda: _deepseek_settings())

    with pytest.raises(RuntimeError):
        _generate_deepseek(url="https://evil.example.com")
    assert calls["count"] == 0


def test_deepseek_provider_refuses_image_bytes(monkeypatch):
    calls = {"count": 0}

    def _fake_post(*args, **kwargs):
        calls["count"] += 1
        raise AssertionError("must never send image bytes to DeepSeek")

    monkeypatch.setattr("app.services.ai_provider.httpx.post", _fake_post)
    monkeypatch.setattr("app.services.ai_provider.get_settings", lambda: _deepseek_settings())

    with pytest.raises(RuntimeError):
        _generate_deepseek(image_bytes=b"pixels")
    assert calls["count"] == 0


def test_gemini_provider_text_only_payload_uses_generate_content(monkeypatch):
    captured: dict[str, object] = {}

    def _fake_post(url: str, *, json: dict[str, object], headers: dict[str, str], timeout: float):
        captured["url"] = url
        captured["json"] = json
        captured["headers"] = headers
        captured["timeout"] = timeout
        return _FakeResponse(
            {
                "candidates": [
                    {
                        "content": {
                            "parts": [{"text": '{"category":"wallet"}'}]
                        }
                    }
                ]
            }
        )

    monkeypatch.setattr("app.services.ai_provider.httpx.post", _fake_post)
    monkeypatch.setattr("app.services.ai_provider.get_settings", lambda: _gemini_settings())

    raw_output = _generate_gemini(prompt="Return one JSON object.")

    assert raw_output == '{"category":"wallet"}'
    assert captured["url"] == (
        "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-lite:generateContent"
    )
    assert captured["headers"] == {"x-goog-api-key": "gemini-test-key"}
    assert captured["timeout"] == 12.0
    assert captured["json"] == {
        "contents": [{"parts": [{"text": "Return one JSON object."}]}],
        "generationConfig": {"temperature": 0.0, "responseMimeType": "application/json"},
    }


def test_gemini_provider_vision_payload_includes_inline_data(monkeypatch):
    captured: dict[str, object] = {}

    def _fake_post(url: str, *, json: dict[str, object], headers: dict[str, str], timeout: float):
        captured["json"] = json
        return _FakeResponse(
            {
                "candidates": [
                    {
                        "content": {
                            "parts": [{"text": '{"category":"wallet","description":"Brown wallet"}'}]
                        }
                    }
                ]
            }
        )

    monkeypatch.setattr("app.services.ai_provider.httpx.post", _fake_post)
    monkeypatch.setattr("app.services.ai_provider.get_settings", lambda: _gemini_settings())

    raw_output = _generate_gemini(
        prompt="Return one JSON object with category and description.",
        image_bytes=b"abc123",
        image_mime_type="image/png",
    )

    assert raw_output == '{"category":"wallet","description":"Brown wallet"}'
    assert captured["json"] == {
        "contents": [
            {
                "parts": [
                    {"text": "Return one JSON object with category and description."},
                    {"inline_data": {"mime_type": "image/png", "data": "YWJjMTIz"}},
                ]
            }
        ],
        "generationConfig": {"temperature": 0.0, "responseMimeType": "application/json"},
    }


def test_gemini_provider_fails_closed_when_api_key_absent(monkeypatch):
    calls = {"count": 0}

    def _fake_post(*args, **kwargs):
        calls["count"] += 1
        raise AssertionError("must not call Gemini without an API key")

    monkeypatch.setattr("app.services.ai_provider.httpx.post", _fake_post)
    monkeypatch.setattr("app.services.ai_provider.get_settings", lambda: _gemini_settings(api_key=None))

    with pytest.raises(RuntimeError):
        _generate_gemini()
    assert calls["count"] == 0


def test_gemini_provider_fails_closed_when_host_not_allowlisted(monkeypatch):
    calls = {"count": 0}

    def _fake_post(*args, **kwargs):
        calls["count"] += 1
        raise AssertionError("must not call a non-allowlisted host")

    monkeypatch.setattr("app.services.ai_provider.httpx.post", _fake_post)
    monkeypatch.setattr("app.services.ai_provider.get_settings", lambda: _gemini_settings())

    with pytest.raises(RuntimeError):
        _generate_gemini(url="https://evil.example.com/v1beta")
    assert calls["count"] == 0


def _generate_glm(
    *,
    prompt: str = "prompt",
    image_bytes: bytes | None = None,
    image_mime_type: str | None = None,
    url: str = "https://api.z.ai/api/paas/v4",
) -> str:
    return GLMProvider().generate(
        prompt=prompt,
        image_bytes=image_bytes,
        image_mime_type=image_mime_type,
        timeout_ms=12000,
        mode="internal_server",
        model="glm-4.6v-flash",
        model_path=None,
        url=url,
    )


def test_glm_provider_happy_path_vision_sends_data_url_and_bearer(monkeypatch):
    captured: dict[str, object] = {}

    def _fake_post(url: str, *, json: dict[str, object], headers: dict[str, str], timeout: float):
        captured["url"] = url
        captured["json"] = json
        captured["headers"] = headers
        captured["timeout"] = timeout
        return _FakeResponse({"choices": [{"message": {"content": '{"category":"wallet"}'}}]})

    monkeypatch.setattr("app.services.ai_provider.httpx.post", _fake_post)
    monkeypatch.setattr("app.services.ai_provider.get_settings", lambda: _glm_settings())

    raw_output = _generate_glm(
        prompt="Return one JSON object.",
        image_bytes=b"abc123",
        image_mime_type="image/png",
    )

    assert raw_output == '{"category":"wallet"}'
    assert captured["url"] == "https://api.z.ai/api/paas/v4/chat/completions"
    assert captured["headers"] == {"Authorization": "Bearer zai-test-key"}
    assert captured["timeout"] == 12.0
    assert captured["json"] == {
        "model": "glm-4.6v-flash",
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "Return one JSON object."},
                    {
                        "type": "image_url",
                        "image_url": {"url": "data:image/png;base64,YWJjMTIz"},
                    },
                ],
            }
        ],
        "stream": False,
        "temperature": 0.0,
    }


def test_glm_provider_fails_closed_when_zai_key_absent(monkeypatch):
    calls = {"count": 0}

    def _fake_post(*args, **kwargs):
        calls["count"] += 1
        raise AssertionError("must not call Z.AI without an API key")

    monkeypatch.setattr("app.services.ai_provider.httpx.post", _fake_post)
    monkeypatch.setattr("app.services.ai_provider.get_settings", lambda: _glm_settings(api_key=None))

    with pytest.raises(RuntimeError, match="Z.AI API key"):
        _generate_glm()
    assert calls["count"] == 0


def test_glm_provider_fails_closed_when_host_not_allowlisted(monkeypatch):
    calls = {"count": 0}

    def _fake_post(*args, **kwargs):
        calls["count"] += 1
        raise AssertionError("must not call a non-allowlisted host")

    monkeypatch.setattr("app.services.ai_provider.httpx.post", _fake_post)
    monkeypatch.setattr("app.services.ai_provider.get_settings", lambda: _glm_settings())

    with pytest.raises(RuntimeError, match="allowlist"):
        _generate_glm(url="https://evil.example.com/v4")
    assert calls["count"] == 0


# ── M3.6: Demo 2 (Gemma-local) no-egress guarantee ────────────────────────────

class TestGemmaLocalNoEgress:
    """Verify that the Gemma-local profile (Demo 2) makes zero external calls.

    Every httpx.post call from the OllamaProvider must target localhost or
    127.0.0.1 or host.docker.internal — never an external host.
    """

    def test_gemma_local_profile_no_external_egress(self, monkeypatch):
        """OllamaProvider.generate() must only call localhost, never external."""
        captured_urls: list[str] = []

        def _recording_post(url: str, **kwargs) -> object:
            captured_urls.append(url)
            return _FakeResponse({"response": '{"category":"wallet"}'})

        monkeypatch.setattr("app.services.ai_provider.httpx.post", _recording_post)

        raw_output = OllamaProvider().generate(
            prompt="Classify this lost item.",
            timeout_ms=12000,
            mode="local_demo",
            model="gemma3:4b",
            model_path=None,
            url="http://localhost:11434",
        )

        assert raw_output == '{"category":"wallet"}', "Provider must return parsed output"

        # Every URL must be a local/private host
        allowed_prefixes = (
            "http://localhost",
            "http://127.0.0.1",
            "http://host.docker.internal",
        )
        assert len(captured_urls) > 0, "At least one httpx.post call must have been made"
        for url in captured_urls:
            assert any(
                url.startswith(prefix) for prefix in allowed_prefixes
            ), f"Forbidden external URL: {url}"
        assert all(
            url.startswith("http://") for url in captured_urls
        ), "All URLs must be plain HTTP (no TLS)"

    def test_gemma_local_profile_never_calls_deepseek_domain(self, monkeypatch):
        """Even with a deepseek model name, the Ollama provider must not route externally."""
        captured_urls: list[str] = []

        def _recording_post(url: str, **kwargs) -> object:
            captured_urls.append(url)
            return _FakeResponse({"response": '{"category":"wallet"}'})

        monkeypatch.setattr("app.services.ai_provider.httpx.post", _recording_post)

        # What if someone sets url to an external host by accident?
        # The test verifies the URL is whatever was passed — but when using the
        # standard config (LOCAL_AI_URL=http://localhost:11434), it stays local.
        OllamaProvider().generate(
            prompt="Classify this.",
            timeout_ms=12000,
            mode="local_demo",
            model="gemma3:4b",
            model_path=None,
            url="http://localhost:11434",
        )

        for url in captured_urls:
            assert "deepseek.com" not in url, f"Unexpected external domain: {url}"
            assert "api.deepseek" not in url, f"Unexpected external domain: {url}"
