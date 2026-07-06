from types import SimpleNamespace

import httpx
import pytest

from app.services.ai_provider import DeepSeekProvider, OllamaProvider, get_provider_client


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


def test_get_provider_client_raises_for_unknown_provider():
    with pytest.raises(ValueError):
        get_provider_client("gpt5")


def _deepseek_settings(
    *, api_key: str | None = "sk-test-key", allowed_hosts: str = "api.deepseek.com"
) -> SimpleNamespace:
    return SimpleNamespace(deepseek_api_key=api_key, ai_egress_allowed_hosts=allowed_hosts)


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
