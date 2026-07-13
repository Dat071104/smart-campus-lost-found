from __future__ import annotations

import hashlib
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.models.access_code import AccessCode, AccessCodeRedemption
from app.models.user import User


def _settings(
    *,
    use_local_ai: bool = True,
    mode: str = "local_demo",
    provider: str = "ollama",
    ai_quota_enabled: bool = False,
) -> SimpleNamespace:
    return SimpleNamespace(
        use_local_ai=use_local_ai,
        local_ai_mode=mode,
        local_ai_provider=provider,
        local_ai_model="gemma3:4b",
        local_ai_timeout_ms=12000,
        local_ai_model_path="C:/private-models/strict-t6.gguf",
        local_ai_url="http://localhost:11434",
        ai_quota_enabled=ai_quota_enabled,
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


def _seed_redemption(db_session, user: User, plaintext: str = "CAP-TEST-CODE") -> AccessCode:
    code = AccessCode(
        code_hash=hashlib.sha256(plaintext.encode()).hexdigest(),
        label="capabilities entitlement test",
        daily_call_quota=20,
        active=True,
        expires_at=None,
        max_redemptions=None,
        times_redeemed=1,
    )
    db_session.add(code)
    db_session.flush()
    db_session.add(AccessCodeRedemption(user_id=user.id, access_code_id=code.id))
    db_session.commit()
    return code


def test_capabilities_entitled_user_sees_ai_true_when_governance_on(
    client, auth_headers, db_session, monkeypatch
):
    """Seeded entitlement must make capabilities truthful under AI_QUOTA_ENABLED."""
    settings = _settings(use_local_ai=True, mode="local_demo", ai_quota_enabled=True)
    _patch_ai_settings(monkeypatch, settings)
    # Keep real settings for store resolution; flip only the governance gate.
    from app.core.config import get_settings as real_get_settings

    monkeypatch.setattr(real_get_settings(), "ai_quota_enabled", True)

    # Resolve the authenticated user from the JWT-backed fixture path.
    from uuid import UUID

    me = client.get("/api/v1/auth/me", headers=auth_headers)
    assert me.status_code == 200
    user_id = UUID(str(me.json()["id"]))
    user = db_session.get(User, user_id)
    assert user is not None
    _seed_redemption(db_session, user)

    response = client.get("/api/v1/capabilities", headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert body == {"text_ai_suggest": True, "vision_suggest": True}
    # Never leak access-code plaintext or hashes.
    assert "CAP-TEST-CODE" not in response.text
    assert "code_hash" not in response.text
    assert "access_code" not in response.text.lower()


def test_capabilities_unentitled_user_sees_ai_false_when_governance_on(
    client, auth_headers, monkeypatch
):
    """Ordinary accounts must not be told AI is usable when governance would reject."""
    settings = _settings(use_local_ai=True, mode="local_demo", ai_quota_enabled=True)
    _patch_ai_settings(monkeypatch, settings)
    from app.core.config import get_settings as real_get_settings

    monkeypatch.setattr(real_get_settings(), "ai_quota_enabled", True)

    response = client.get("/api/v1/capabilities", headers=auth_headers)
    assert response.status_code == 200
    assert response.json() == {
        "text_ai_suggest": False,
        "vision_suggest": False,
    }

    # Governance remains fail-closed for unentitled accounts on text AI.
    suggest = client.post(
        "/api/v1/text-ai/suggest",
        headers=auth_headers,
        json={"description": "Found a wallet near the library."},
    )
    assert suggest.status_code == 200
    body = suggest.json()
    assert body["ok"] is False
    assert body["reason"] == "access_code_required"
    assert "CAP-TEST-CODE" not in suggest.text
    assert "deepseek" not in suggest.text.lower()


def test_capabilities_quota_off_still_config_true_for_authenticated_user(
    client, auth_headers, monkeypatch
):
    """When governance is disabled, capabilities follow environment AI flags only."""
    _patch_ai_settings(
        monkeypatch, _settings(use_local_ai=True, mode="local_demo", ai_quota_enabled=False)
    )
    response = client.get("/api/v1/capabilities", headers=auth_headers)
    assert response.status_code == 200
    assert response.json() == {
        "text_ai_suggest": True,
        "vision_suggest": True,
    }
