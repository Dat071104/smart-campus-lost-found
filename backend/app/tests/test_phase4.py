from __future__ import annotations

from uuid import uuid4
import pytest
from app.models.enums import PostStatus

VALID_DRAFT_PAYLOAD = {
    "post_type": "lost",
    "category": "wallet",
    "description": "Mất ví Nguyễn Văn An gần Thư Viện, liên hệ SĐT: 0938123432",
    "private_identifying_info": "Ví màu nâu, có CCCD: 079203004525 và email: nguyenvana@student.edu.vn",
    "location_text": "Thư Viện tầng 1",
    "event_time_start": "2026-06-22T08:00:00+07:00",
    "event_time_end": "2026-06-22T12:00:00+07:00",
}

class TestPhase4Endpoints:
    # Helper to create a draft for tests
    def _create_draft(self, client, auth_headers):
        response = client.post("/api/v1/posts/drafts", json=VALID_DRAFT_PAYLOAD, headers=auth_headers)
        assert response.status_code == 201
        return response.json()["id"]

    # 1. Preview requires auth
    def test_preview_requires_auth(self, client):
        fake_id = str(uuid4())
        response = client.post(f"/api/v1/posts/drafts/{fake_id}/preview")
        assert response.status_code == 401
        data = response.json()
        assert data["error_code"] == "authentication_required"
        assert "message_key" in data

    # 2. Publish requires auth
    def test_publish_requires_auth(self, client):
        fake_id = str(uuid4())
        response = client.post(f"/api/v1/posts/drafts/{fake_id}/publish", json={"confirm": True})
        assert response.status_code == 401
        data = response.json()
        assert data["error_code"] == "authentication_required"
        assert "message_key" in data

    # 3. Preview owner-only
    def test_preview_owner_only(self, client, auth_headers, get_or_create_second_user_headers):
        draft_id = self._create_draft(client, auth_headers)
        second_headers = get_or_create_second_user_headers()

        response = client.post(f"/api/v1/posts/drafts/{draft_id}/preview", headers=second_headers)
        assert response.status_code == 403
        data = response.json()
        assert data["error_code"] == "forbidden"
        assert "message_key" in data

    # 4. Publish owner-only
    def test_publish_owner_only(self, client, auth_headers, get_or_create_second_user_headers):
        draft_id = self._create_draft(client, auth_headers)
        second_headers = get_or_create_second_user_headers()

        response = client.post(f"/api/v1/posts/drafts/{draft_id}/publish", json={"confirm": True}, headers=second_headers)
        assert response.status_code == 403
        data = response.json()
        assert data["error_code"] == "forbidden"
        assert "message_key" in data

    # 5. Preview does not set active or write public fields to DB
    def test_preview_does_not_set_active_or_save(self, client, auth_headers):
        draft_id = self._create_draft(client, auth_headers)

        # Call preview API
        preview_resp = client.post(f"/api/v1/posts/drafts/{draft_id}/preview", headers=auth_headers)
        assert preview_resp.status_code == 200
        preview_data = preview_resp.json()
        assert preview_data["status"] == "draft"
        assert "N**** V**** A" in preview_data["description_public"]

        # Verify draft detail in DB is still un-sanitized and status remains draft
        detail_resp = client.get(f"/api/v1/posts/drafts/{draft_id}", headers=auth_headers)
        assert detail_resp.status_code == 200
        detail_data = detail_resp.json()
        assert detail_data["status"] == "draft"
        assert detail_data["title_public"] == ""
        assert detail_data["description_public"] is None

    # 6. Publish sets active and saves only after explicit confirm
    def test_publish_sets_active_after_confirm(self, client, auth_headers):
        draft_id = self._create_draft(client, auth_headers)

        # Call publish API
        publish_resp = client.post(f"/api/v1/posts/drafts/{draft_id}/publish", json={"confirm": True}, headers=auth_headers)
        assert publish_resp.status_code == 200
        publish_data = publish_resp.json()
        assert publish_data["status"] == "active"
        assert "N**** V**** A" in publish_data["description_public"]
        assert "093 *** **32" in publish_data["description_public"]

        # Verify in DB
        detail_resp = client.get(f"/api/v1/posts/drafts/{draft_id}", headers=auth_headers)
        assert detail_resp.status_code == 200
        detail_data = detail_resp.json()
        assert detail_data["status"] == "active"
        assert "N**** V**** A" in detail_data["description_public"]

    # 7. Direct publish without confirm flag is rejected
    def test_publish_without_confirm_rejected(self, client, auth_headers):
        draft_id = self._create_draft(client, auth_headers)

        # confirm = False
        response = client.post(f"/api/v1/posts/drafts/{draft_id}/publish", json={"confirm": False}, headers=auth_headers)
        assert response.status_code == 400
        data = response.json()
        assert data["error_code"] == "publish_not_confirmed"
        assert "message_key" in data

    # 8. Preview and publish responses exclude private fields
    def test_preview_and_publish_exclude_private_fields(self, client, auth_headers):
        draft_id = self._create_draft(client, auth_headers)

        # Preview response check
        preview_resp = client.post(f"/api/v1/posts/drafts/{draft_id}/preview", headers=auth_headers)
        assert preview_resp.status_code == 200
        preview_data = preview_resp.json()
        assert "description_private" not in preview_data
        assert "raw_form_json_private" not in preview_data

        # Publish response check
        publish_resp = client.post(f"/api/v1/posts/drafts/{draft_id}/publish", json={"confirm": True}, headers=auth_headers)
        assert publish_resp.status_code == 200
        publish_data = publish_resp.json()
        assert "description_private" not in publish_data
        assert "raw_form_json_private" not in publish_data

    # 9. Private fields remain stored but are not returned in public response
    def test_private_fields_remain_stored_but_hidden(self, client, auth_headers):
        draft_id = self._create_draft(client, auth_headers)

        # Publish
        client.post(f"/api/v1/posts/drafts/{draft_id}/publish", json={"confirm": True}, headers=auth_headers)

        # Check details endpoint (which shows private fields to owner)
        detail_resp = client.get(f"/api/v1/posts/drafts/{draft_id}", headers=auth_headers)
        assert detail_resp.status_code == 200
        detail_data = detail_resp.json()
        # Owner CAN see private fields
        assert "Nguyễn Văn An" in detail_data["description_private"]
        assert "079203004525" in detail_data["description_private"]

    # 10. Non-draft cannot preview or publish again
    def test_non_draft_cannot_preview_or_publish_again(self, client, auth_headers):
        draft_id = self._create_draft(client, auth_headers)

        # Publish it
        publish_resp = client.post(f"/api/v1/posts/drafts/{draft_id}/publish", json={"confirm": True}, headers=auth_headers)
        assert publish_resp.status_code == 200

        # Try preview again
        preview_resp2 = client.post(f"/api/v1/posts/drafts/{draft_id}/preview", headers=auth_headers)
        assert preview_resp2.status_code == 400
        assert preview_resp2.json()["error_code"] == "post_not_draft"

        # Try publish again
        publish_resp2 = client.post(f"/api/v1/posts/drafts/{draft_id}/publish", json={"confirm": True}, headers=auth_headers)
        assert publish_resp2.status_code == 400
        assert publish_resp2.json()["error_code"] == "post_not_draft"

    # 11. Raw PII does not appear in preview/publish responses
    def test_raw_pii_absent_from_responses(self, client, auth_headers):
        draft_id = self._create_draft(client, auth_headers)

        preview_resp = client.post(f"/api/v1/posts/drafts/{draft_id}/preview", headers=auth_headers)
        preview_text = str(preview_resp.json())
        assert "Nguyễn Văn An" not in preview_text
        assert "0938123432" not in preview_text
        assert "079203004525" not in preview_text
        assert "nguyenvana@student.edu.vn" not in preview_text

        publish_resp = client.post(f"/api/v1/posts/drafts/{draft_id}/publish", json={"confirm": True}, headers=auth_headers)
        publish_text = str(publish_resp.json())
        assert "Nguyễn Văn An" not in publish_text
        assert "0938123432" not in publish_text
        assert "079203004525" not in publish_text
        assert "nguyenvana@student.edu.vn" not in publish_text

    # 12. Nonexistent post returns standard error shape
    def test_nonexistent_post_returns_standard_error(self, client, auth_headers):
        fake_id = str(uuid4())
        response = client.post(f"/api/v1/posts/drafts/{fake_id}/preview", headers=auth_headers)
        assert response.status_code == 404
        data = response.json()
        assert data["error_code"] == "post_not_found"
        assert "message_key" in data
