from types import SimpleNamespace

from app.api.routes.posts import _resolve_category_for_draft
from app.models.enums import PostCategory, PostType
from app.schemas.post import DraftCreateRequest
from app.services.sanitizer import sanitize_text


def _user(locale: str = "vi") -> SimpleNamespace:
    return SimpleNamespace(locale=SimpleNamespace(value=locale))


def _payload(*, description: str | None, private_identifying_info: str | None = None) -> DraftCreateRequest:
    return DraftCreateRequest(
        post_type=PostType.LOST,
        category=PostCategory.OTHER,
        description=description,
        location_text="Library",
        private_identifying_info=private_identifying_info,
        raw_form_json_private={"student_id": "2251120345"} if private_identifying_info else None,
    )


def test_disabled_mode_keeps_other_and_skips_gateway(monkeypatch):
    monkeypatch.setattr(
        "app.api.routes.posts.get_settings",
        lambda: SimpleNamespace(use_local_ai=False, local_ai_mode="disabled"),
    )

    def _unexpected_call(*_args, **_kwargs):
        raise AssertionError("suggest_category_ai should not be called when local AI is disabled")

    monkeypatch.setattr("app.api.routes.posts.suggest_category_ai", _unexpected_call)

    category = _resolve_category_for_draft(
        _payload(description="Lost my wallet near the library."),
        _user(),
    )

    assert category == PostCategory.OTHER


def test_successful_gateway_result_adopts_valid_category(monkeypatch):
    monkeypatch.setattr(
        "app.api.routes.posts.get_settings",
        lambda: SimpleNamespace(use_local_ai=True, local_ai_mode="local_demo"),
    )
    captured = {}
    raw_description = (
        "Toi gap nguyen van an o san bong, goi 0938123432, email nguyenvana@student.edu.vn"
    )

    def _mock_suggest(request, *, settings=None, client=None):
        captured["request"] = request
        captured["settings"] = settings
        assert client is None
        return {
            "ok": True,
            "category": "wallet",
            "source": "ai",
            "reason": "ok",
            "latency_ms": 12,
        }

    monkeypatch.setattr("app.api.routes.posts.suggest_category_ai", _mock_suggest)

    category = _resolve_category_for_draft(
        _payload(
            description=raw_description,
            private_identifying_info="Call 0901234567 and student id 2251120345",
        ),
        _user(locale="vi"),
    )

    assert category == PostCategory.WALLET
    assert captured["settings"].use_local_ai is True
    assert captured["request"].locale == "vi"
    assert captured["request"].sanitized_text == sanitize_text(raw_description)
    assert "nguyen van an" not in captured["request"].sanitized_text
    assert "0938123432" not in captured["request"].sanitized_text
    assert "0901234567" not in captured["request"].sanitized_text
    assert "2251120345" not in captured["request"].sanitized_text


def test_fallback_gateway_result_keeps_other(monkeypatch):
    monkeypatch.setattr(
        "app.api.routes.posts.get_settings",
        lambda: SimpleNamespace(use_local_ai=True, local_ai_mode="local_demo"),
    )
    calls = {"count": 0}

    def _mock_suggest(request, *, settings=None, client=None):
        calls["count"] += 1
        assert request.sanitized_text == "Lost my backpack near the canteen."
        return {
            "ok": False,
            "category": None,
            "source": "fallback",
            "reason": "fallback_unknown_category",
            "latency_ms": 8,
        }

    monkeypatch.setattr("app.api.routes.posts.suggest_category_ai", _mock_suggest)

    category = _resolve_category_for_draft(
        _payload(description="Lost my backpack near the canteen."),
        _user(locale="en"),
    )

    assert category == PostCategory.OTHER
    assert calls["count"] == 1


def test_empty_sanitized_description_skips_gateway(monkeypatch):
    monkeypatch.setattr(
        "app.api.routes.posts.get_settings",
        lambda: SimpleNamespace(use_local_ai=True, local_ai_mode="local_demo"),
    )

    def _unexpected_call(*_args, **_kwargs):
        raise AssertionError("suggest_category_ai should not be called for empty sanitized text")

    monkeypatch.setattr("app.api.routes.posts.suggest_category_ai", _unexpected_call)

    category = _resolve_category_for_draft(
        _payload(description=None),
        _user(),
    )

    assert category == PostCategory.OTHER
