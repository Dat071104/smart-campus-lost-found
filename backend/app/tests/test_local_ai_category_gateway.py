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


def _settings(*, use_local_ai: bool = True, mode: str = "local_demo") -> SimpleNamespace:
    return SimpleNamespace(
        use_local_ai=use_local_ai,
        local_ai_mode=mode,
        local_ai_model="Qwen/Qwen3-4B-Instruct-2507",
        local_ai_timeout_ms=1500,
        local_ai_model_path=None,
        local_ai_url="http://localhost:11434",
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
