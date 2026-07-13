from types import SimpleNamespace

import httpx
import pytest

from app.services.ai_key_pool import (
    configured_key_slots,
    reset_key_pool_cooldowns,
    run_with_provider_key_pool,
)
from app.services.local_ai_category_gateway import (
    CategorySuggestionRequest,
    suggest_text_autofill,
)
from app.services.vision_gateway import VisionSuggestionRequest, suggest_vision_autofill


@pytest.fixture(autouse=True)
def _reset_pool_state() -> None:
    reset_key_pool_cooldowns()
    yield
    reset_key_pool_cooldowns()


def _settings(**overrides):
    values = {
        "deepseek_api_key": None,
        "deepseek_api_key_slot_1": None,
        "deepseek_api_key_slot_2": None,
        "deepseek_api_key_slot_3": None,
        "gemini_api_key": None,
        "gemini_api_key_slot_1": None,
        "gemini_api_key_slot_2": None,
        "gemini_api_key_slot_3": None,
        "zai_api_key": None,
        "zai_api_key_slot_1": None,
        "zai_api_key_slot_2": None,
        "zai_api_key_slot_3": None,
        "ai_key_cooldown_seconds": 65.0,
        "use_local_ai": True,
        "local_ai_mode": "internal_server",
        "local_ai_provider": "ollama",
        "local_ai_model": "gemma3:4b",
        "local_ai_timeout_ms": 60000,
        "ai_hosted_timeout_ms": 20000,
        "local_ai_model_path": None,
        "local_ai_url": "http://ollama.test",
        "ai_text_provider": "deepseek",
        "ai_text_model": "deepseek-v4-flash",
        "ai_text_model_path": None,
        "ai_text_url": "https://api.deepseek.test",
        "ai_vision_provider": "glm",
        "ai_vision_model": "glm-4.6v-flash",
        "ai_vision_model_path": None,
        "ai_vision_url": "https://glm.test",
        "ai_vision_fallback_provider": "gemini",
        "ai_vision_fallback_model": "gemini-2.5-flash-lite",
        "ai_vision_fallback_url": "https://gemini.test",
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def _status_error(status: int) -> httpx.HTTPStatusError:
    request = httpx.Request("POST", "https://provider.test")
    response = httpx.Response(status, request=request)
    return httpx.HTTPStatusError("provider failure", request=request, response=response)


def test_numbered_pool_slots_override_legacy_key() -> None:
    settings = _settings(zai_api_key="legacy", zai_api_key_slot_1="one", zai_api_key_slot_2="two")

    assert [(slot.slot, slot.api_key) for slot in configured_key_slots(settings, "glm")] == [
        (1, "one"),
        (2, "two"),
    ]


def test_quota_error_rotates_immediately_to_next_slot_and_cools_failed_slot() -> None:
    settings = _settings(zai_api_key_slot_1="one", zai_api_key_slot_2="two")
    calls: list[str | None] = []

    def _invoke(key: str | None) -> str:
        calls.append(key)
        if key == "one":
            raise _status_error(429)
        return "ok"

    assert run_with_provider_key_pool(settings=settings, provider="glm", invoke=_invoke) == "ok"
    assert calls == ["one", "two"]

    calls.clear()
    assert run_with_provider_key_pool(settings=settings, provider="glm", invoke=lambda key: calls.append(key) or "ok") == "ok"
    assert calls == ["two"]


def test_timeout_cools_current_slot_without_exhausting_pool_in_one_request() -> None:
    settings = _settings(gemini_api_key_slot_1="one", gemini_api_key_slot_2="two")
    calls: list[str | None] = []

    with pytest.raises(httpx.TimeoutException):
        run_with_provider_key_pool(
            settings=settings,
            provider="gemini",
            invoke=lambda key: calls.append(key) or (_ for _ in ()).throw(httpx.TimeoutException("slow")),
        )
    assert calls == ["one"]

    calls.clear()
    assert run_with_provider_key_pool(settings=settings, provider="gemini", invoke=lambda key: calls.append(key) or "ok") == "ok"
    assert calls == ["two"]


def test_text_autofill_falls_back_to_local_after_hosted_timeout(monkeypatch) -> None:
    settings = _settings(deepseek_api_key_slot_1="text-one")
    providers: list[tuple[str, int]] = []

    class _Provider:
        def __init__(self, name: str) -> None:
            self.name = name

        def generate(self, **kwargs) -> str:
            providers.append((self.name, kwargs["timeout_ms"]))
            if self.name == "deepseek":
                assert kwargs["api_key"] == "text-one"
                raise httpx.TimeoutException("hosted timeout")
            return ('{"category":"wallet","description":"Wallet",'
                    '"location_text":"Library","event_time_start":"",'
                    '"event_time_end":"","assistant_hint":"",'
                    '"missing_fields":[]}')

    monkeypatch.setattr(
        "app.services.local_ai_category_gateway.get_provider_client",
        lambda name: _Provider(name),
    )

    result = suggest_text_autofill(
        CategorySuggestionRequest(sanitized_text="Found a wallet near library", locale="en"),
        settings=settings,
    )

    assert result["ok"] is True
    assert result["category"] == "wallet"
    assert providers == [("deepseek", 20000), ("ollama", 60000)]


def test_vision_moves_to_configured_fallback_after_glm_timeout(monkeypatch) -> None:
    settings = _settings(zai_api_key_slot_1="vision-one", gemini_api_key_slot_1="vision-two")
    providers: list[str] = []

    class _Provider:
        def __init__(self, name: str) -> None:
            self.name = name

        def generate(self, **kwargs) -> str:
            providers.append(self.name)
            if self.name == "glm":
                assert kwargs["api_key"] == "vision-one"
                raise httpx.TimeoutException("glm timeout")
            assert self.name == "gemini"
            assert kwargs["api_key"] == "vision-two"
            return '{"category":"wallet","description":"Brown wallet"}'

    monkeypatch.setattr(
        "app.services.vision_gateway.get_provider_client",
        lambda name: _Provider(name),
    )

    result = suggest_vision_autofill(VisionSuggestionRequest(image_bytes=b"image"), settings=settings)

    assert result["ok"] is True
    assert result["category"] == "wallet"
    assert providers == ["glm", "gemini"]
