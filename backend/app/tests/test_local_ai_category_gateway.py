from types import SimpleNamespace

import httpx

from app.services.local_ai_category_gateway import (
    CategorySuggestionRequest,
    suggest_category_ai,
)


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


def _settings(
    *,
    use_local_ai: bool = True,
    mode: str = "local_demo",
    provider: str = "ollama",
    url: str = "http://localhost:11434",
    text_provider: str | None = None,
    text_model: str | None = None,
    text_url: str | None = None,
) -> SimpleNamespace:
    return SimpleNamespace(
        use_local_ai=use_local_ai,
        local_ai_mode=mode,
        local_ai_provider=provider,
        local_ai_model="gemma3:4b",
        local_ai_timeout_ms=12000,
        local_ai_model_path=None,
        local_ai_url=url,
        ai_text_provider=text_provider,
        ai_text_model=text_model,
        ai_text_model_path=None,
        ai_text_url=text_url,
    )


def _deepseek_provider_settings(*, api_key: str | None = "sk-test-key", allowed_hosts: str = "api.deepseek.com") -> SimpleNamespace:
    return SimpleNamespace(deepseek_api_key=api_key, ai_egress_allowed_hosts=allowed_hosts)


def _patch_deepseek_post(monkeypatch, fake_post) -> None:
    monkeypatch.setattr("app.services.ai_provider.httpx.post", fake_post)
    monkeypatch.setattr(
        "app.services.ai_provider.get_settings", lambda: _deepseek_provider_settings()
    )


def test_use_local_ai_false_returns_disabled():
    client = FakeClient(response='{"category":"wallet"}')

    result = suggest_category_ai(
        CategorySuggestionRequest(sanitized_text="Found a wallet near the library."),
        client=client,
        settings=_settings(use_local_ai=False),
    )

    assert result == {
        "ok": False,
        "category": None,
        "source": "disabled",
        "reason": "disabled",
        "latency_ms": None,
    }
    assert client.calls == 0


def test_valid_ai_raw_json_returns_ai_category():
    result = suggest_category_ai(
        CategorySuggestionRequest(sanitized_text="Found a wallet near the library."),
        client=FakeClient(response='{"category":"wallet"}'),
        settings=_settings(),
    )

    assert result["ok"] is True
    assert result["category"] == "wallet"
    assert result["source"] == "ai"
    assert result["reason"] == "ok"
    assert isinstance(result["latency_ms"], int)
    assert result["latency_ms"] >= 0


def test_wrapper_ai_raw_output_is_parsed():
    result = suggest_category_ai(
        CategorySuggestionRequest(sanitized_text="Lost student card in the canteen."),
        client=FakeClient(response='</tool_call>\n\n{"category":"student_card"}'),
        settings=_settings(),
    )

    assert result["ok"] is True
    assert result["category"] == "student_card"
    assert result["source"] == "ai"
    assert result["reason"] == "ok"


def test_malformed_ai_output_falls_back():
    result = suggest_category_ai(
        CategorySuggestionRequest(sanitized_text="Lost my phone near the stadium."),
        client=FakeClient(response="This looks like a phone"),
        settings=_settings(),
    )

    assert result["ok"] is False
    assert result["category"] is None
    assert result["source"] == "fallback"
    assert result["reason"] == "fallback_malformed_output"
    assert isinstance(result["latency_ms"], int)


def test_timeout_falls_back():
    result = suggest_category_ai(
        CategorySuggestionRequest(sanitized_text="Found keys at the gate."),
        client=FakeClient(error=TimeoutError("timeout")),
        settings=_settings(),
    )

    assert result["ok"] is False
    assert result["category"] is None
    assert result["source"] == "fallback"
    assert result["reason"] == "fallback_timeout"
    assert isinstance(result["latency_ms"], int)


def test_httpx_timeout_falls_back():
    result = suggest_category_ai(
        CategorySuggestionRequest(sanitized_text="Found keys at the gate."),
        client=FakeClient(error=httpx.TimeoutException("timeout")),
        settings=_settings(),
    )

    assert result["ok"] is False
    assert result["category"] is None
    assert result["source"] == "fallback"
    assert result["reason"] == "fallback_timeout"


def test_unknown_category_falls_back():
    result = suggest_category_ai(
        CategorySuggestionRequest(sanitized_text="Found a backpack near the lab."),
        client=FakeClient(response='{"category":"backpack"}'),
        settings=_settings(),
    )

    assert result["ok"] is False
    assert result["category"] is None
    assert result["source"] == "fallback"
    assert result["reason"] == "fallback_unknown_category"


def test_pii_bearing_ai_raw_output_falls_back():
    result = suggest_category_ai(
        CategorySuggestionRequest(sanitized_text="Found a wallet near the library."),
        client=FakeClient(response='<think>call 0938123432</think>{"category":"wallet"}'),
        settings=_settings(),
    )

    assert result["ok"] is False
    assert result["category"] is None
    assert result["source"] == "fallback"
    assert result["reason"] == "fallback_pii_detected"


def test_ai_client_exception_falls_back():
    result = suggest_category_ai(
        CategorySuggestionRequest(sanitized_text="Lost electronics in room A1."),
        client=FakeClient(error=RuntimeError("server error")),
        settings=_settings(),
    )

    assert result["ok"] is False
    assert result["category"] is None
    assert result["source"] == "fallback"
    assert result["reason"] == "fallback_ai_error"


def test_raw_input_private_text_is_not_exposed_in_response():
    raw_private_text = "Call me at 0938123432 about the lost wallet."
    result = suggest_category_ai(
        CategorySuggestionRequest(sanitized_text=raw_private_text),
        client=FakeClient(response='{"category":"wallet"}'),
        settings=_settings(),
    )

    assert result["ok"] is False
    assert result["category"] is None
    assert result["source"] == "fallback"
    assert result["reason"] == "fallback_pii_detected"
    assert "0938123432" not in str(result)
    assert "Call me at" not in str(result)
    assert "raw_output" not in str(result)
    assert "prompt" not in str(result)
    assert "cleaned_text" not in str(result)
    assert set(result.keys()) == {"ok", "category", "source", "reason", "latency_ms"}


def test_default_client_routes_through_configured_provider(monkeypatch):
    captured: dict[str, object] = {}

    def _fake_post(url: str, *, json: dict[str, object], timeout: float):
        captured["url"] = url
        return SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {"response": '{"category":"wallet"}'},
        )

    monkeypatch.setattr("app.services.ai_provider.httpx.post", _fake_post)

    result = suggest_category_ai(
        CategorySuggestionRequest(sanitized_text="Found a wallet near the library."),
        settings=_settings(provider="ollama"),
    )

    assert result["ok"] is True
    assert result["category"] == "wallet"
    assert captured["url"] == "http://localhost:11434/api/generate"


def test_default_client_fails_closed_for_unknown_provider():
    result = suggest_category_ai(
        CategorySuggestionRequest(sanitized_text="Found a wallet near the library."),
        settings=_settings(provider="not-a-real-provider"),
    )

    assert result["ok"] is False
    assert result["category"] is None
    assert result["source"] == "fallback"
    assert result["reason"] == "fallback_ai_error"


def test_default_client_routes_through_configured_deepseek_provider(monkeypatch):
    captured: dict[str, object] = {}

    def _fake_post(url: str, *, json: dict[str, object], headers: dict[str, str], timeout: float):
        captured["url"] = url
        captured["json"] = json
        captured["headers"] = headers
        return SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {"choices": [{"message": {"content": '{"category":"wallet"}'}}]},
        )

    _patch_deepseek_post(monkeypatch, _fake_post)

    result = suggest_category_ai(
        CategorySuggestionRequest(sanitized_text="Found a wallet near the library."),
        settings=_settings(provider="deepseek", url="https://api.deepseek.com"),
    )

    assert result["ok"] is True
    assert result["category"] == "wallet"
    assert captured["url"] == "https://api.deepseek.com/chat/completions"
    assert captured["headers"] == {"Authorization": "Bearer sk-test-key"}
    assert "images" not in captured["json"]


def test_text_ai_specific_provider_overrides_local_defaults(monkeypatch):
    captured: dict[str, object] = {}

    def _fake_post(url: str, *, json: dict[str, object], headers: dict[str, str], timeout: float):
        captured["url"] = url
        captured["json"] = json
        captured["headers"] = headers
        return SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {"choices": [{"message": {"content": '{"category":"wallet"}'}}]},
        )

    _patch_deepseek_post(monkeypatch, _fake_post)

    result = suggest_category_ai(
        CategorySuggestionRequest(sanitized_text="Found a wallet near the library."),
        settings=_settings(
            provider="ollama",
            url="http://localhost:11434",
            text_provider="deepseek",
            text_model="deepseek-v4-flash",
            text_url="https://api.deepseek.com",
        ),
    )

    assert result["ok"] is True
    assert result["category"] == "wallet"
    assert captured["url"] == "https://api.deepseek.com/chat/completions"
    assert captured["headers"] == {"Authorization": "Bearer sk-test-key"}
    assert captured["json"]["model"] == "deepseek-v4-flash"


def test_deepseek_timeout_falls_back_through_gateway(monkeypatch):
    def _fake_post(url: str, *, json: dict[str, object], headers: dict[str, str], timeout: float):
        raise httpx.TimeoutException("timed out")

    _patch_deepseek_post(monkeypatch, _fake_post)

    result = suggest_category_ai(
        CategorySuggestionRequest(sanitized_text="Found keys at the gate."),
        settings=_settings(provider="deepseek", url="https://api.deepseek.com"),
    )

    assert result["ok"] is False
    assert result["source"] == "fallback"
    assert result["reason"] == "fallback_timeout"


def test_deepseek_5xx_falls_back_through_gateway(monkeypatch):
    request = httpx.Request("POST", "https://api.deepseek.com/chat/completions")
    response = httpx.Response(500, request=request)
    _patch_deepseek_post(monkeypatch, lambda *a, **k: response)

    result = suggest_category_ai(
        CategorySuggestionRequest(sanitized_text="Found keys at the gate."),
        settings=_settings(provider="deepseek", url="https://api.deepseek.com"),
    )

    assert result["ok"] is False
    assert result["source"] == "fallback"
    assert result["reason"] == "fallback_ai_error"


def test_deepseek_429_falls_back_through_gateway(monkeypatch):
    request = httpx.Request("POST", "https://api.deepseek.com/chat/completions")
    response = httpx.Response(429, request=request)
    _patch_deepseek_post(monkeypatch, lambda *a, **k: response)

    result = suggest_category_ai(
        CategorySuggestionRequest(sanitized_text="Found keys at the gate."),
        settings=_settings(provider="deepseek", url="https://api.deepseek.com"),
    )

    assert result["ok"] is False
    assert result["source"] == "fallback"
    assert result["reason"] == "fallback_ai_error"


def test_deepseek_malformed_response_falls_back_through_gateway(monkeypatch):
    _patch_deepseek_post(
        monkeypatch,
        lambda *a, **k: SimpleNamespace(raise_for_status=lambda: None, json=lambda: {"unexpected": "shape"}),
    )

    result = suggest_category_ai(
        CategorySuggestionRequest(sanitized_text="Lost my phone near the stadium."),
        settings=_settings(provider="deepseek", url="https://api.deepseek.com"),
    )

    assert result["ok"] is False
    assert result["source"] == "fallback"
    assert result["reason"] == "fallback_ai_error"


def test_deepseek_raw_pii_in_output_falls_back_through_gateway(monkeypatch):
    _patch_deepseek_post(
        monkeypatch,
        lambda *a, **k: SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {
                "choices": [
                    {"message": {"content": '{"category":"wallet","note":"call 0938123432"}'}}
                ]
            },
        ),
    )

    result = suggest_category_ai(
        CategorySuggestionRequest(sanitized_text="Found a wallet near the library."),
        settings=_settings(provider="deepseek", url="https://api.deepseek.com"),
    )

    assert result["ok"] is False
    assert result["source"] == "fallback"
    assert result["reason"] == "fallback_pii_detected"
    assert "0938123432" not in str(result)


def test_deepseek_masked_identifier_fragment_falls_back_via_strict_key_contract(monkeypatch):
    # The category contract requires *exactly one* key ("category"); an extra field
    # (masked or not) is rejected as "extra_keys" before it could ever reach a caller,
    # regardless of provider. See M3.2 PLAN.md §6 for why this is the real mechanism
    # rather than a dedicated masked-fragment scanner.
    _patch_deepseek_post(
        monkeypatch,
        lambda *a, **k: SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {
                "choices": [{"message": {"content": '{"category":"wallet","note":"0912***678"}'}}]
            },
        ),
    )

    result = suggest_category_ai(
        CategorySuggestionRequest(sanitized_text="Found a wallet near the library."),
        settings=_settings(provider="deepseek", url="https://api.deepseek.com"),
    )

    assert result["ok"] is False
    assert result["source"] == "fallback"
    assert result["reason"] == "fallback_malformed_output"
    assert "0912" not in str(result)


def test_deepseek_key_absent_fails_closed_through_gateway(monkeypatch):
    calls = {"count": 0}

    def _fake_post(*args, **kwargs):
        calls["count"] += 1
        raise AssertionError("must not call DeepSeek without an API key")

    monkeypatch.setattr("app.services.ai_provider.httpx.post", _fake_post)
    monkeypatch.setattr(
        "app.services.ai_provider.get_settings",
        lambda: _deepseek_provider_settings(api_key=None),
    )

    result = suggest_category_ai(
        CategorySuggestionRequest(sanitized_text="Found a wallet near the library."),
        settings=_settings(provider="deepseek", url="https://api.deepseek.com"),
    )

    assert result["ok"] is False
    assert result["source"] == "fallback"
    assert result["reason"] == "fallback_ai_error"
    assert calls["count"] == 0


def test_deepseek_egress_not_allowlisted_fails_closed_through_gateway(monkeypatch):
    calls = {"count": 0}

    def _fake_post(*args, **kwargs):
        calls["count"] += 1
        raise AssertionError("must not call a non-allowlisted host")

    monkeypatch.setattr("app.services.ai_provider.httpx.post", _fake_post)
    monkeypatch.setattr(
        "app.services.ai_provider.get_settings", lambda: _deepseek_provider_settings()
    )

    result = suggest_category_ai(
        CategorySuggestionRequest(sanitized_text="Found a wallet near the library."),
        settings=_settings(provider="deepseek", url="https://evil.example.com"),
    )

    assert result["ok"] is False
    assert result["source"] == "fallback"
    assert result["reason"] == "fallback_ai_error"
    assert calls["count"] == 0


def test_deepseek_failures_never_log_api_key_or_prompt(monkeypatch, caplog):
    import logging

    caplog.set_level(logging.DEBUG)
    secret_key = "sk-super-secret-value"
    private_text = "Call me at 0938123432 about the lost wallet."

    # Case A: key absent.
    monkeypatch.setattr(
        "app.services.ai_provider.httpx.post",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("unreachable")),
    )
    monkeypatch.setattr(
        "app.services.ai_provider.get_settings",
        lambda: _deepseek_provider_settings(api_key=None),
    )
    suggest_category_ai(
        CategorySuggestionRequest(sanitized_text=private_text),
        settings=_settings(provider="deepseek", url="https://api.deepseek.com"),
    )

    # Case B: timeout, with a real key configured this time.
    monkeypatch.setattr(
        "app.services.ai_provider.httpx.post",
        lambda *a, **k: (_ for _ in ()).throw(httpx.TimeoutException("timed out")),
    )
    monkeypatch.setattr(
        "app.services.ai_provider.get_settings",
        lambda: _deepseek_provider_settings(api_key=secret_key),
    )
    suggest_category_ai(
        CategorySuggestionRequest(sanitized_text=private_text),
        settings=_settings(provider="deepseek", url="https://api.deepseek.com"),
    )

    # Case C: malformed API response.
    monkeypatch.setattr(
        "app.services.ai_provider.httpx.post",
        lambda *a, **k: SimpleNamespace(raise_for_status=lambda: None, json=lambda: {}),
    )
    suggest_category_ai(
        CategorySuggestionRequest(sanitized_text=private_text),
        settings=_settings(provider="deepseek", url="https://api.deepseek.com"),
    )

    assert secret_key not in caplog.text
    assert "0938123432" not in caplog.text
    assert private_text not in caplog.text
