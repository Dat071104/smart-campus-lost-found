import pytest

from app.services.ai_provider import OllamaProvider, get_provider_client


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


def test_get_provider_client_raises_for_unknown_provider():
    with pytest.raises(ValueError):
        get_provider_client("deepseek")
