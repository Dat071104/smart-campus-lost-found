from __future__ import annotations

from types import SimpleNamespace

import pytest


def _settings(*, use_local_ai: bool = True, mode: str = "local_demo", provider: str = "ollama") -> SimpleNamespace:
    return SimpleNamespace(
        use_local_ai=use_local_ai,
        local_ai_mode=mode,
        local_ai_provider=provider,
        local_ai_model="gemma3:4b",
        local_ai_timeout_ms=12000,
        local_ai_model_path="C:/private-models/strict-t6.gguf",
        local_ai_url="http://localhost:11434",
    )


def _patch_ai_settings(monkeypatch: pytest.MonkeyPatch, settings: SimpleNamespace) -> None:
    monkeypatch.setattr("app.api.routes.capabilities.get_settings", lambda: settings)
    monkeypatch.setattr("app.api.routes.text_ai.get_settings", lambda: settings)
    monkeypatch.setattr("app.api.routes.vision.get_settings", lambda: settings)


@pytest.mark.parametrize("path", ["/capabilities", "/api/v1/capabilities"])
def test_capabilities_mode0_returns_all_false_and_booleans_only(client, auth_headers, monkeypatch, path):
    _patch_ai_settings(monkeypatch, _settings(use_local_ai=False, mode="disabled"))

    response = client.get(path, headers=auth_headers)

    assert response.status_code == 200
    assert response.json() == {
        "text_ai_suggest": False,
        "vision_suggest": False,
    }
    assert set(response.json().keys()) == {"text_ai_suggest", "vision_suggest"}
    for forbidden_key in ("local_ai_model", "local_ai_url", "local_ai_provider", "local_ai_model_path"):
        assert forbidden_key not in response.text


def test_capabilities_flags_flip_true_when_ai_enabled(client, auth_headers, monkeypatch):
    _patch_ai_settings(monkeypatch, _settings(use_local_ai=True, mode="local_demo"))

    response = client.get("/api/v1/capabilities", headers=auth_headers)

    assert response.status_code == 200
    assert response.json() == {
        "text_ai_suggest": True,
        "vision_suggest": True,
    }


@pytest.mark.parametrize(
    ("use_local_ai", "mode", "expected_enabled"),
    [
        (False, "disabled", False),
        (True, "local_demo", True),
    ],
)
def test_capabilities_text_flag_matches_text_ai_disabled_contract(
    client,
    auth_headers,
    monkeypatch,
    use_local_ai,
    mode,
    expected_enabled,
):
    _patch_ai_settings(monkeypatch, _settings(use_local_ai=use_local_ai, mode=mode))

    if expected_enabled:
        monkeypatch.setattr(
            "app.api.routes.text_ai.suggest_category_ai",
            lambda request, *, settings: {
                "ok": True,
                "category": "wallet",
                "source": "ai",
                "reason": "ok",
                "latency_ms": 5,
            },
        )
    else:
        monkeypatch.setattr(
            "app.api.routes.text_ai.suggest_category_ai",
            lambda *_args, **_kwargs: (_ for _ in ()).throw(
                AssertionError("suggest_category_ai should not run when AI is disabled")
            ),
        )

    capabilities_response = client.get("/api/v1/capabilities", headers=auth_headers)
    suggest_response = client.post(
        "/api/v1/text-ai/suggest",
        headers=auth_headers,
        json={"description": "Found a wallet near the library."},
    )

    assert capabilities_response.status_code == 200
    assert suggest_response.status_code == 200
    assert capabilities_response.json()["text_ai_suggest"] is expected_enabled
    assert (suggest_response.json()["source"] != "disabled") is expected_enabled


def test_capabilities_requires_authentication(client):
    response = client.get("/api/v1/capabilities")

    assert response.status_code in (401, 403)


def test_capabilities_stays_boolean_only_and_provider_agnostic_with_deepseek(
    client, auth_headers, monkeypatch
):
    _patch_ai_settings(
        monkeypatch, _settings(use_local_ai=True, mode="internal_server", provider="deepseek")
    )

    response = client.get("/api/v1/capabilities", headers=auth_headers)

    assert response.status_code == 200
    assert response.json() == {
        "text_ai_suggest": True,
        "vision_suggest": True,
    }
    assert set(response.json().keys()) == {"text_ai_suggest", "vision_suggest"}
    for forbidden_key in ("deepseek", "local_ai_model", "local_ai_url", "local_ai_provider", "local_ai_model_path"):
        assert forbidden_key not in response.text
