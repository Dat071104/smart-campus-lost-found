import pytest
from unittest.mock import patch
from fastapi.testclient import TestClient
from app.main import app
from app.core.config import get_settings
from app.services.sanitizer import build_public_preview, sanitize_text, contains_raw_pii
from app.services.local_ai import local_ai_gateway
from app.models.enums import PostCategory

client = TestClient(app)


def test_app_works_with_use_local_ai_false(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "use_local_ai", False)

    # When USE_LOCAL_AI is False, is_available is False
    assert not local_ai_gateway.is_available()

    # build_public_preview should output standard deterministic sanitized text
    title, desc, loc = build_public_preview(
        post_type="lost",
        category="phone",
        description_private="My phone is 0938123432",
        location_text="Library",
        locale="vi",
    )
    assert "093 *** **32" in desc
    assert "0938123432" not in desc


def test_deterministic_sanitizer_works_unchanged():
    # Test that standard regex masking behaves as expected
    assert sanitize_text("0938123432") == "093 *** **32"
    assert sanitize_text("2251120345") == "225****345"
    assert sanitize_text("079203004525") == "079******525"
    assert sanitize_text("nguyenvana@student.edu.vn") == "n***a@student.edu.vn"
    assert sanitize_text("59A1-12345") == "59A1-***45"


def test_contains_raw_pii_checks():
    assert contains_raw_pii("Contact me at 0938123432") is True
    assert contains_raw_pii("MSSV 2251120345") is True
    assert contains_raw_pii("CCCD 079203004525") is True
    assert contains_raw_pii("email: test@gmail.com") is True
    assert contains_raw_pii("license: 59A1-12345") is True

    # Masked values should return False
    assert contains_raw_pii("Contact me at 093 *** **32") is False
    assert contains_raw_pii("MSSV 225****345") is False
    assert contains_raw_pii("CCCD 079******525") is False
    assert contains_raw_pii("email: t***t@gmail.com") is False
    assert contains_raw_pii("license: 59A1-***45") is False


def test_ai_gateway_timeout_fallback(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "use_local_ai", True)

    # Mock health_check to return True and rewrite to raise exception/timeout
    with patch.object(local_ai_gateway, "health_check", return_value=True), \
         patch.object(local_ai_gateway, "rewrite_public_post", side_effect=Exception("Timeout occurred")):

        # Should gracefully fall back to deterministic sanitizer
        title, desc, loc = build_public_preview(
            post_type="lost",
            category="phone",
            description_private="Phone number is 0938123432",
            location_text="Library",
            locale="vi",
        )
        assert "093 *** **32" in desc
        assert "0938123432" not in desc


def test_missing_ollama_fallback(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "use_local_ai", True)

    # Mock health check to fail
    with patch.object(local_ai_gateway, "health_check", return_value=False):
        title, desc, loc = build_public_preview(
            post_type="lost",
            category="phone",
            description_private="Contact 0938123432",
            location_text="Library",
            locale="vi",
        )
        assert "093 *** **32" in desc


def test_malformed_ai_json_fallback(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "use_local_ai", True)

    with patch.object(local_ai_gateway, "health_check", return_value=True), \
         patch.object(local_ai_gateway, "rewrite_public_post", return_value=None):

        title, desc, loc = build_public_preview(
            post_type="lost",
            category="phone",
            description_private="Contact 0938123432",
            location_text="Library",
            locale="vi",
        )
        assert "093 *** **32" in desc


def test_unsafe_ai_output_rejected(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "use_local_ai", True)

    # Mock AI returning text that contains unmasked phone number
    with patch.object(local_ai_gateway, "health_check", return_value=True), \
         patch.object(local_ai_gateway, "rewrite_public_post", return_value="Here is the phone: 0938123432"):

        title, desc, loc = build_public_preview(
            post_type="lost",
            category="phone",
            description_private="Contact 0938123432",
            location_text="Library",
            locale="vi",
        )
        # Should reject AI output because it contains raw PII, falling back to deterministic sanitizer
        assert desc == "Contact 093 *** **32"


def test_regex_pre_mask_runs_before_ai(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "use_local_ai", True)

    called_with_text = None

    def mock_rewrite(input_text, locale, category):
        nonlocal called_with_text
        called_with_text = input_text
        return "Polite description without PII"

    with patch.object(local_ai_gateway, "health_check", return_value=True), \
         patch.object(local_ai_gateway, "rewrite_public_post", side_effect=mock_rewrite), \
         patch.object(local_ai_gateway, "detect_soft_pii", return_value={"contains_pii": False}):

        build_public_preview(
            post_type="lost",
            category="phone",
            description_private="Contact 0938123432",
            location_text="Library",
            locale="vi",
        )
        # Verify the AI was called with the pre-masked/sanitized text, not raw PII!
        assert called_with_text == "Contact 093 *** **32"


def test_suggest_category_works_under_local_ai(client, auth_headers, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "use_local_ai", True)

    with patch.object(local_ai_gateway, "health_check", return_value=True), \
         patch.object(local_ai_gateway, "suggest_category", return_value="phone") as mock_suggest:

        payload = {
            "post_type": "lost",
            "category": "other",
            "description": "Lost my phone at stadium",
            "location_text": "Stadium",
        }
        response = client.post("/api/v1/posts/drafts", json=payload, headers=auth_headers)
        assert response.status_code == 201
        data = response.json()

        # Verify category was suggested and updated
        assert data["category"] == "phone"
        mock_suggest.assert_called_once()


def test_suggest_category_failure_does_not_block_creation(client, auth_headers, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "use_local_ai", True)

    with patch.object(local_ai_gateway, "health_check", return_value=True), \
         patch.object(local_ai_gateway, "suggest_category", side_effect=Exception("Ollama down")) as mock_suggest:

        payload = {
            "post_type": "lost",
            "category": "other",
            "description": "Lost my wallet",
            "location_text": "Stadium",
        }
        response = client.post("/api/v1/posts/drafts", json=payload, headers=auth_headers)
        # Should not block creation, returning 201 with category "other"
        assert response.status_code == 201
        data = response.json()
        assert data["category"] == "other"
        mock_suggest.assert_called_once()


def test_no_private_fields_leaked_in_public_endpoints(client, auth_headers, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "use_local_ai", True)

    with patch.object(local_ai_gateway, "health_check", return_value=True), \
         patch.object(local_ai_gateway, "rewrite_public_post", return_value="Clean rewritten description"), \
         patch.object(local_ai_gateway, "detect_soft_pii", return_value={"contains_pii": False}):

        # 1. Create a draft with private fields
        payload = {
            "post_type": "lost",
            "category": "phone",
            "description": "Lost iPhone",
            "private_identifying_info": "SĐT 0938123432 - Secret note: gold case",
            "location_text": "Room 101",
        }
        create_res = client.post("/api/v1/posts/drafts", json=payload, headers=auth_headers)
        assert create_res.status_code == 201
        draft = create_res.json()
        draft_id = draft["id"]

        # 2. Preview the draft
        preview_res = client.post(f"/api/v1/posts/drafts/{draft_id}/preview", headers=auth_headers)
        assert preview_res.status_code == 200
        preview = preview_res.json()
        preview_token = preview["preview_token"]

        # 3. Publish the draft
        publish_payload = {
            "confirm": True,
            "preview_token": preview_token
        }
        pub_res = client.post(f"/api/v1/posts/drafts/{draft_id}/publish", json=publish_payload, headers=auth_headers)
        assert pub_res.status_code == 200

        # 4. Access the public post endpoint
        public_res = client.get(f"/api/v1/posts/{draft_id}")
        assert public_res.status_code == 200
        public_post = public_res.json()

        # Verify private fields are not present
        assert "description_private" not in public_post
        assert "raw_form_json_private" not in public_post
        assert "gold case" not in (public_post.get("description_public") or "")
        assert "0938123432" not in (public_post.get("description_public") or "")
