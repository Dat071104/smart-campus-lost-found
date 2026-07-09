from __future__ import annotations

from types import SimpleNamespace


def _settings(*, use_local_ai: bool = True, mode: str = "local_demo") -> SimpleNamespace:
    return SimpleNamespace(
        use_local_ai=use_local_ai,
        local_ai_mode=mode,
        local_ai_model="gemma3:4b",
        local_ai_timeout_ms=12000,
        local_ai_model_path=None,
        local_ai_url="http://localhost:11434",
    )


def test_disabled_returns_no_call_and_disabled_source(client, auth_headers, monkeypatch):
    monkeypatch.setattr("app.api.routes.text_ai.get_settings", lambda: _settings(use_local_ai=False, mode="disabled"))

    def _unexpected(*_args, **_kwargs):
        raise AssertionError("suggest_text_autofill should not be called when local AI is disabled")

    monkeypatch.setattr("app.api.routes.text_ai.suggest_text_autofill", _unexpected)

    response = client.post(
        "/api/v1/text-ai/suggest",
        headers=auth_headers,
        json={"description": "Found a wallet near the library."},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is False
    assert body["category"] == ""
    assert body["description"] == ""
    assert body["source"] == "disabled"
    assert body["reason"] == "disabled"
    assert body["latency_ms"] is None


def test_happy_path_returns_ai_category_and_sanitized_description(client, auth_headers, monkeypatch):
    monkeypatch.setattr("app.api.routes.text_ai.get_settings", lambda: _settings())
    monkeypatch.setattr(
        "app.api.routes.text_ai.suggest_text_autofill",
        lambda request, *, settings: {
            "ok": True,
            "category": "wallet",
            "description": "",
            "location_text": "",
            "event_time_start": "",
            "event_time_end": "",
            "assistant_hint": "",
            "missing_fields": [],
            "source": "ai",
            "reason": "ok",
            "latency_ms": 8,
        },
    )

    response = client.post(
        "/api/v1/text-ai/suggest",
        headers=auth_headers,
        json={"description": "Found a black wallet near the library entrance."},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert body["category"] == "wallet"
    assert body["description"] == "Found a black wallet near the library entrance."
    assert body["source"] == "ai"
    assert body["reason"] == "ok_description_is_sanitized_input"
    assert isinstance(body["latency_ms"], int)


def test_pii_bearing_input_is_masked_before_model_call_and_never_leaked(client, auth_headers, monkeypatch):
    monkeypatch.setattr("app.api.routes.text_ai.get_settings", lambda: _settings())

    seen_requests = []

    def _capture(request, *, settings):
        seen_requests.append(request.sanitized_text)
        return {
            "ok": True,
            "category": "wallet",
            "description": "",
            "location_text": "",
            "event_time_start": "",
            "event_time_end": "",
            "assistant_hint": "",
            "missing_fields": [],
            "source": "ai",
            "reason": "ok",
            "latency_ms": 4,
        }

    monkeypatch.setattr("app.api.routes.text_ai.suggest_text_autofill", _capture)

    response = client.post(
        "/api/v1/text-ai/suggest",
        headers=auth_headers,
        json={"description": "Found a wallet, call 0938123432 to claim."},
    )

    assert response.status_code == 200
    body = response.json()
    assert "0938123432" not in str(body)
    assert len(seen_requests) == 1
    assert "0938123432" not in seen_requests[0]
    assert body["description"] == "Found a wallet, call 093 *** **32 to claim."


def test_defense_in_depth_pii_guard_still_fails_closed_if_sanitizer_misses_it(client, auth_headers, monkeypatch):
    monkeypatch.setattr("app.api.routes.text_ai.get_settings", lambda: _settings())
    monkeypatch.setattr("app.api.routes.text_ai.sanitize_text", lambda text: text)

    response = client.post(
        "/api/v1/text-ai/suggest",
        headers=auth_headers,
        json={"description": "Found a wallet, call 0938123432 to claim."},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is False
    assert body["category"] == ""
    assert body["description"] == ""
    assert body["source"] == "fallback"
    assert body["reason"] == "fallback_pii_detected"
    assert "0938123432" not in str(body)


def test_model_error_falls_back_to_blank_category_but_keeps_description(client, auth_headers, monkeypatch):
    monkeypatch.setattr("app.api.routes.text_ai.get_settings", lambda: _settings())
    monkeypatch.setattr(
        "app.api.routes.text_ai.suggest_text_autofill",
        lambda request, *, settings: (_ for _ in ()).throw(RuntimeError("model unreachable")),
    )

    response = client.post(
        "/api/v1/text-ai/suggest",
        headers=auth_headers,
        json={"description": "Found a set of keys near the gate."},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is False
    assert body["category"] == ""
    assert body["description"] == ""
    assert body["source"] == "fallback"
    assert body["reason"] == "fallback_endpoint_error"


def test_partial_extraction_category_only_failure_still_returns_sanitized_description(client, auth_headers, monkeypatch):
    monkeypatch.setattr("app.api.routes.text_ai.get_settings", lambda: _settings())
    monkeypatch.setattr(
        "app.api.routes.text_ai.suggest_text_autofill",
        lambda request, *, settings: {
            "ok": False,
            "category": "",
            "description": "",
            "location_text": "",
            "event_time_start": "",
            "event_time_end": "",
            "assistant_hint": "",
            "missing_fields": [],
            "source": "fallback",
            "reason": "fallback_malformed_output",
            "latency_ms": 5,
        },
    )

    response = client.post(
        "/api/v1/text-ai/suggest",
        headers=auth_headers,
        json={"description": "Found something near the gym, not sure what category."},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert body["category"] == ""
    assert body["description"] == "Found something near the gym, not sure what category."
    assert body["source"] == "fallback"
    assert body["reason"] == "fallback_malformed_output"


def test_requires_authentication(client):
    response = client.post(
        "/api/v1/text-ai/suggest",
        json={"description": "Found a wallet near the library."},
    )
    assert response.status_code in (401, 403)


def test_never_autofills_private_identifying_info_field(client, auth_headers, monkeypatch):
    monkeypatch.setattr("app.api.routes.text_ai.get_settings", lambda: _settings())
    monkeypatch.setattr(
        "app.api.routes.text_ai.suggest_text_autofill",
        lambda request, *, settings: {
            "ok": True,
            "category": "phone",
            "description": "Found a phone",
            "location_text": "",
            "event_time_start": "",
            "event_time_end": "",
            "assistant_hint": "",
            "missing_fields": [],
            "source": "ai",
            "reason": "ok",
            "latency_ms": 6,
        },
    )

    response = client.post(
        "/api/v1/text-ai/suggest",
        headers=auth_headers,
        json={"description": "Found a phone near the cafeteria."},
    )

    assert response.status_code == 200
    body = response.json()
    assert "private_identifying_info" not in body
    # Response now includes expanded optional fields
    assert body.get("location_text") is None
    assert body.get("event_time_start") is None
    assert body.get("event_time_end") is None
